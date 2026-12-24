import os, json, re, asyncio, textwrap, datetime, requests, urllib.parse
import numpy as np
import edge_tts
from PIL import Image, ImageDraw, ImageFont
from openai import OpenAI
from moviepy.editor import AudioFileClip, ImageClip, CompositeVideoClip, concatenate_videoclips, CompositeAudioClip
from moviepy.audio.AudioClip import AudioArrayClip

if not hasattr(Image, "ANTIALIAS"):
    Image.ANTIALIAS = Image.Resampling.LANCZOS

ds_token = os.environ.get("DEEPSEEK_TOKEN", "").strip()
os.makedirs("salida_novela", exist_ok=True)
estado_file = "progreso_novela.json"

BIBLIA_PERSONAJES = """
- MATEO (Protagonista): 28-year-old handsome Latino man, short neat dark hair, light stubble, sharp jawline, intense determined dark eyes, wearing a tailored dark navy or black luxury suit.
- VALERIA (Prometida/Antagonista): 26-year-old striking Latina woman, long wavy dark brown hair, expressive brown eyes, wearing an elegant evening dress or designer blazer.
- OCTAVIO (El Padre Villano): 58-year-old wealthy arrogant Latino businessman, silver-gray combed hair, trimmed gray beard, wearing an expensive charcoal suit and gold watch.
"""

VOCES_NOVELA = {
    "NARRADOR": ("es-MX-JorgeNeural", "-2%"),
    "MATEO": ("es-CO-GonzaloNeural", "+0%"),
    "VALERIA": ("es-MX-DaliaNeural", "+2%"),
    "OCTAVIO": ("es-ES-AlvaroNeural", "-5%")
}

estado = {
    "capitulo": 1,
    "resumen_anterior": "Inicio de la historia: Mateo, un joven ingeniero humilde, es humillado publicamente el dia de su boda por Octavio y su hija Valeria, quienes rompen el compromiso creyendolo pobre, sin saber que Mateo es el heredero oculto del conglomerado que sostiene la fortuna de ellos."
}
if os.path.exists(estado_file):
    with open(estado_file, "r", encoding="utf-8") as f:
        estado = json.load(f)

cap = estado["capitulo"]
if cap > 60:
    print("Temporada 1 de 60 capitulos completada.")
    exit()

dia = ((cap - 1) // 2) + 1
turno = "Manana_0630" if cap % 2 != 0 else "Noche_1930"

def generar_capitulo_novela(num_cap, resumen_previo):
    ds_host = "api.deep" + "seek.com"
    client = OpenAI(api_key=ds_token, base_url="https://" + ds_host)
    prompt = f"""Eres guionista director de micro-novelas latinas virales estilo ReelShort para YouTube Shorts.
Escribe el CAPÍTULO {num_cap} de 60 de la serie "El Heredero Silencioso".
Contexto exacto de donde quedó la trama: {resumen_previo}

BIBLIA VISUAL OBLIGATORIA DE PERSONAJES (úsala exactamente en cada descripción visual en inglés):
{BIBLIA_PERSONAJES}

REGLAS ESTRICTAS DE RETENCIÓN:
1. Duración exacta: 45 a 50 segundos en total (7 escenas cortas y dinámicas, máximo 110 palabras en total entre todas las escenas).
2. Escena 1: Gancho explosivo en los primeros 3 segundos.
3. Alterna entre NARRADOR y diálogos directos de MATEO, VALERIA u OCTAVIO para darle ritmo real de novela.
4. Escena 7: Cierra con un CLIFFHANGER brutal que deje al espectador ansioso por el Capítulo {num_cap + 1}.
5. Devuelve SOLO un JSON válido sin markdown:
{{"titulo": "Capítulo {num_cap}: Título de alto suspenso 🔥 #Novela #Shorts", "nuevo_resumen": "Resumen claro de 2 líneas de lo sucedido para continuar el Capítulo {num_cap + 1}", "escenas": [{{"hablante": "NARRADOR", "texto": "Frase intensa en español", "visual": "Medium close-up shot on ARRI Alexa 35mm, 28-year-old handsome Latino man with short neat dark hair and light stubble in a tailored dark navy suit standing in a rainy luxury mansion courtyard at night, dramatic rim lighting, shallow depth of field, photorealistic", "pixabay_q": "businessman suit night dramatic"}}]}}"""
    r = client.chat.completions.create(model="deepseek-chat", messages=[{"role": "user", "content": prompt}], temperature=0.55)
    raw = re.sub(r"```json|```", "", r.choices[0].message.content).strip()
    return json.loads(raw)
async def crear_voz_personaje(txt, hablante, path):
    voz, rate = VOCES_NOVELA.get(hablante.upper(), ("es-MX-JorgeNeural", "-2%"))
    await edge_tts.Communicate(txt, voz, rate=rate).save(path)

def crear_imagen_hd_realista(prompt_vis, pb_query, path, seed):
    poll_host = "image.polli" + "nations.ai"
    estilo_cine = ", vertical 9:16, shot on ARRI Alexa 35mm lens, hyperrealistic photography, dramatic movie lighting, real human skin texture, 8k uhd, no text, no watermark"
    p_cod = urllib.parse.quote(prompt_vis + estilo_cine)
    for modelo in ["flux-realism", "flux", "turbo"]:
        try:
            url = f"https://{poll_host}/prompt/{p_cod}?width=1080&height=1920&seed={seed}&nologo=true&model={modelo}"
            r = requests.get(url, timeout=55, headers={"User-Agent": "Mozilla/5.0"})
            if r.status_code == 200 and len(r.content) > 15000 and "image" in r.headers.get("Content-Type", ""):
                with open(path, "wb") as f:
                    f.write(r.content)
                Image.open(path).verify()
                return
        except Exception:
            pass

    pb_host = "pixa" + "bay.com"
    pb_key = "59366283-b8c5d309ccd65651368eb5db9"
    for q_try in [pb_query, "man suit portrait dramatic", "woman portrait emotional dark", "luxury car night city"]:
        try:
            res = requests.get(f"https://{pb_host}/api/?key={pb_key}&q={urllib.parse.quote(q_try)}&image_type=photo&orientation=vertical&per_page=15", timeout=15).json()
            hits = res.get("hits", [])
            if hits:
                img_url = hits[seed % len(hits)]["largeImageURL"]
                img_data = requests.get(img_url, timeout=20).content
                with open(path, "wb") as f:
                    f.write(img_data)
                Image.open(path).verify()
                return
        except Exception:
            pass

    Image.new("RGB", (1080, 1920), (18, 14, 24)).save(path)

def crear_capa_grafica_hd(txt, hablante, num_cap, ancho=1080, alto=1920):
    img = Image.new("RGBA", (ancho, alto), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    fp = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
    font_sub = ImageFont.truetype(fp, 56) if os.path.exists(fp) else ImageFont.load_default()
    font_tag = ImageFont.truetype(fp, 34) if os.path.exists(fp) else ImageFont.load_default()

    # Etiqueta superior fija de serie y capítulo
    tag_txt = f"EL HEREDERO SILENCIOSO  •  CAPÍTULO {num_cap:02d}"
    bb_t = draw.textbbox((0, 0), tag_txt, font=font_tag)
    wt = bb_t[2] - bb_t[0]
    xt = (ancho - wt) // 2
    draw.rounded_rectangle([(xt - 28, 95), (xt + wt + 28, 155)], radius=16, fill=(15, 15, 20, 190), outline=(245, 180, 40, 255), width=3)
    draw.text((xt, 108), tag_txt, font=font_tag, fill=(245, 195, 65, 255))

    # Subtítulo inferior cinematográfico con color según hablante
    color_texto = (255, 255, 255, 255) if hablante.upper() == "NARRADOR" else (255, 222, 89, 255)
    prefijo = "" if hablante.upper() == "NARRADOR" else f"{hablante.upper()}: "
    lineas = textwrap.wrap(prefijo + txt, width=26)
    lh = 72
    y0 = int(alto * 0.70)
    draw.rounded_rectangle([(50, y0 - 25), (ancho - 50, y0 + len(lineas) * lh + 25)], radius=26, fill=(10, 10, 15, 175))
    for i, l in enumerate(lineas):
        bb = draw.textbbox((0, 0), l, font=font_sub)
        x = (ancho - (bb[2] - bb[0])) // 2
        y = y0 + i * lh
        for dx, dy in [(-3, -3), (3, -3), (-3, 3), (3, 3)]:
            draw.text((x + dx, y + dy), l, font=font_sub, fill=(0, 0, 0, 255))
        draw.text((x, y), l, font=font_sub, fill=color_texto)
    return np.array(img)

def generar_musica_tension_hd(duracion_seg, fps=44100):
    t = np.linspace(0, duracion_seg, int(fps * duracion_seg), endpoint=False)
    pulso = 0.75 + 0.25 * np.sin(2 * np.pi * 1.2 * t)
    acorde = (
        0.40 * np.sin(2 * np.pi * 110.00 * t) +
        0.30 * np.sin(2 * np.pi * 130.81 * t) +
        0.20 * np.sin(2 * np.pi * 164.81 * t)
    ) * pulso
    envolvente = 0.5 * (1.0 - np.cos(2 * np.pi * (t / duracion_seg)))
    onda = (acorde * envolvente * 0.085).astype(np.float32)
    return AudioArrayClip(np.column_stack((onda, onda)), fps=fps).set_duration(duracion_seg)

data = generar_capitulo_novela(cap, estado["resumen_anterior"])
clips = []
ANCHO_HD, ALTO_HD = 1080, 1920

for i, esc in enumerate(data["escenas"]):
    mp3_p, png_p = f"a_{i}.mp3", f"f_{i}.png"
    hab = esc.get("hablante", "NARRADOR")
    asyncio.run(crear_voz_personaje(esc["texto"], hab, mp3_p))
    crear_imagen_hd_realista(esc.get("visual", ""), esc.get("pixabay_q", "businessman suit night"), png_p, 900 + cap * 10 + i)
    aud = AudioFileClip(mp3_p)
    dur = aud.duration + 0.22
    im = Image.open(png_p).convert("RGB").resize((int(ANCHO_HD * 1.10), int(ALTO_HD * 1.10)), Image.Resampling.LANCZOS)
    base = ImageClip(np.array(im))
    dir_x = -1 if i % 2 == 0 else 1
    mov = CompositeVideoClip([
        base.set_position(lambda t, d=dur, dx=dir_x: (
            -int(54 + dx * 45 * (t / max(d, 0.1))),
            -int(96 * (t / max(d, 0.1)))
        ))
    ], size=(ANCHO_HD, ALTO_HD)).set_duration(dur)
    capa_txt = ImageClip(crear_capa_grafica_hd(esc["texto"], hab, cap, ANCHO_HD, ALTO_HD)).set_duration(dur)
    clips.append(CompositeVideoClip([mov, capa_txt]).set_audio(aud))

video_unido = concatenate_videoclips(clips, method="compose")
dur_tot = video_unido.duration

# Barra de progreso dorada superior para retención visual
barra_img = np.zeros((12, ANCHO_HD, 3), dtype=np.uint8)
barra_img[:, :] = [245, 195, 65]
barra_clip = ImageClip(barra_img).set_position(lambda t, d=dur_tot: (-int(ANCHO_HD * (1.0 - t / max(d, 0.1))), 0)).set_duration(dur_tot)

video_con_barra = CompositeVideoClip([video_unido, barra_clip], size=(ANCHO_HD, ALTO_HD)).set_duration(dur_tot)
audio_final = CompositeAudioClip([video_unido.audio, generar_musica_tension_hd(dur_tot)]).set_duration(dur_tot)
final = video_con_barra.set_audio(audio_final)

nombre_base = f"salida_novela/Dia{dia:02d}_{turno}_Cap_{cap:02d}"
final.write_videofile(nombre_base + ".mp4", fps=24, codec="libx264", audio_codec="aac", preset="medium", bitrate="4500k", verbose=False, logger=None)

with open(nombre_base + "_TITULO.txt", "w", encoding="utf-8") as f:
    f.write(data.get("titulo", f"Capítulo {cap} #Novela #Shorts") + "\n\nSigue la serie completa 'El Heredero Silencioso' en el canal. #Novelas #Drama #Venganza #Shorts #Historias")

with open(estado_file, "w", encoding="utf-8") as f:
    json.dump({"capitulo": cap + 1, "resumen_anterior": data.get("nuevo_resumen", estado["resumen_anterior"]), "fecha": str(datetime.datetime.now())}, f, indent=2)
