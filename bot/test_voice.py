"""Проверка Iris-ASR в GitHub Actions: синтетическая фраза (espeak-ng) → текст → маршрут."""
import asyncio
import subprocess
import time

import voice

PHRASES = [("ru", "У меня несколько кредитов, куда гасить в первую очередь?"),
           ("ru", "Как вернуть страховку после досрочного погашения?"),
           ("kk", "Менде бірнеше несие бар, қайсысын бірінші өтеу керек?"),
           ("kk", "Сақтандыруды қалай қайтаруға болады?")]


async def main():
    voice.start_loading()
    t0 = time.time()
    while voice.state() == "loading":
        await asyncio.sleep(2)
    print("state:", voice.state(), "load seconds:", round(time.time() - t0))
    for lang, ph in PHRASES:
        subprocess.run(["espeak-ng", "-v", lang, "-s", "140", "-w", "/tmp/t.wav", ph], check=True)
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", "/tmp/t.wav", "-c:a", "libopus", "/tmp/t.oga"], check=True)
        t = time.time()
        text = await voice.transcribe(open("/tmp/t.oga", "rb").read())
        print(f"{ph!r} -> {text!r} | intent={voice.intent(text)} | lang={voice.detect_lang(text)} | {time.time() - t:.1f}s")


asyncio.run(main())
