"""Windows'un kendi sesleriyle metinden WAV üretir (metin bilgisayardan çıkmaz)."""
import asyncio
import base64

from winrt.windows.media.speechsynthesis import SpeechSynthesizer
from winrt.windows.storage.streams import DataReader

from ortak import Hata


def sesler():
    return [{"ad": v.display_name, "dil": v.language} for v in SpeechSynthesizer.all_voices]


async def _uret(metin, dil):
    ses = next((v for v in SpeechSynthesizer.all_voices if v.language.lower().startswith(dil)), None)
    if ses is None:
        raise Hata("Bu dil için Windows sesi kurulu değil.")
    s = SpeechSynthesizer()
    s.voice = ses
    akis = await s.synthesize_text_to_stream_async(metin)
    n = akis.size
    okur = DataReader(akis.get_input_stream_at(0))
    await okur.load_async(n)
    veri = bytearray(n)
    okur.read_bytes(veri)
    okur.close()
    akis.close()
    s.close()
    return bytes(veri)


def konus(metin, dil):
    return "data:audio/wav;base64," + base64.b64encode(asyncio.run(_uret(metin[:3000], dil))).decode()
