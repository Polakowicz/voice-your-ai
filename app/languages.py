"""Languages on offer, and working out which one a text is in."""
import re
import threading
from collections import namedtuple

Language = namedtuple("Language", "name code_block table starter sample")

# "starter" is spoken once to create a stand-in voice until the person adds one.
# "sample" is spoken in voice tests and generated voices.
LANGUAGES = {
    "en": Language("English", "Code block.", "Table.",
                   "Hello, this is a temporary voice. You can replace it with your own recording.",
                   "Good morning. Today I will read your messages aloud, clearly and at a calm pace."),
    "pl": Language("Polish", "Blok kodu.", "Tabela.",
                   "Cześć, to jest głos tymczasowy. Możesz go zastąpić własnym nagraniem.",
                   "Dzień dobry. Dzisiaj będę czytać twoje wiadomości na głos, wyraźnie i spokojnie."),
    "de": Language("German", "Codeblock.", "Tabelle.",
                   "Hallo, das ist eine vorläufige Stimme. Du kannst sie durch deine eigene Aufnahme ersetzen.",
                   "Guten Morgen. Heute lese ich deine Nachrichten laut vor, deutlich und in ruhigem Tempo."),
    "fr": Language("French", "Bloc de code.", "Tableau.",
                   "Bonjour, ceci est une voix temporaire. Vous pouvez la remplacer par votre propre enregistrement.",
                   "Bonjour. Aujourd'hui, je vais lire vos messages à voix haute, clairement et calmement."),
    "es": Language("Spanish", "Bloque de código.", "Tabla.",
                   "Hola, esta es una voz temporal. Puedes reemplazarla con tu propia grabación.",
                   "Buenos días. Hoy voy a leer tus mensajes en voz alta, con claridad y con calma."),
    "it": Language("Italian", "Blocco di codice.", "Tabella.",
                   "Ciao, questa è una voce temporanea. Puoi sostituirla con la tua registrazione.",
                   "Buongiorno. Oggi leggerò i tuoi messaggi ad alta voce, in modo chiaro e tranquillo."),
    "pt": Language("Portuguese", "Bloco de código.", "Tabela.",
                   "Olá, esta é uma voz temporária. Você pode substituí-la pela sua própria gravação.",
                   "Bom dia. Hoje vou ler as suas mensagens em voz alta, com clareza e com calma."),
    "nl": Language("Dutch", "Codeblok.", "Tabel.",
                   "Hallo, dit is een tijdelijke stem. Je kunt deze vervangen door je eigen opname.",
                   "Goedemorgen. Vandaag lees ik je berichten hardop voor, duidelijk en rustig."),
    "cs": Language("Czech", "Blok kódu.", "Tabulka.",
                   "Dobrý den, toto je dočasný hlas. Můžete ho nahradit vlastní nahrávkou.",
                   "Dobré ráno. Dnes budu číst vaše zprávy nahlas, zřetelně a v klidu."),
    "uk": Language("Ukrainian", "Блок коду.", "Таблиця.",
                   "Привіт, це тимчасовий голос. Ви можете замінити його власним записом.",
                   "Доброго ранку. Сьогодні я буду читати ваші повідомлення вголос, чітко і спокійно."),
    "ru": Language("Russian", "Блок кода.", "Таблица.",
                   "Привет, это временный голос. Вы можете заменить его своей записью.",
                   "Доброе утро. Сегодня я буду читать ваши сообщения вслух, чётко и спокойно."),
    "tr": Language("Turkish", "Kod bloğu.", "Tablo.",
                   "Merhaba, bu geçici bir ses. Onu kendi kaydınızla değiştirebilirsiniz.",
                   "Günaydın. Bugün mesajlarınızı net ve sakin bir şekilde sesli okuyacağım."),
    "sv": Language("Swedish", "Kodblock.", "Tabell.",
                   "Hej, det här är en tillfällig röst. Du kan ersätta den med din egen inspelning.",
                   "God morgon. I dag ska jag läsa dina meddelanden högt, tydligt och lugnt."),
    "ja": Language("Japanese", "コードブロック。", "表。",
                   "こんにちは。これは仮の声です。自分の録音に置き換えることができます。",
                   "おはようございます。今日はあなたのメッセージを、はっきりと落ち着いて読み上げます。"),
    "ko": Language("Korean", "코드 블록.", "표.",
                   "안녕하세요. 이것은 임시 목소리입니다. 직접 녹음한 목소리로 바꿀 수 있습니다.",
                   "좋은 아침입니다. 오늘은 메시지를 또렷하고 차분하게 읽어 드리겠습니다."),
    "zh": Language("Chinese", "代码块。", "表格。",
                   "你好,这是一个临时的声音。你可以用自己的录音来替换它。",
                   "早上好。今天我会清楚、平静地为你朗读消息。"),
    "hi": Language("Hindi", "कोड ब्लॉक।", "तालिका।",
                   "नमस्ते, यह एक अस्थायी आवाज़ है। आप इसे अपनी रिकॉर्डिंग से बदल सकते हैं।",
                   "सुप्रभात। आज मैं आपके संदेश साफ़ और शांत आवाज़ में पढ़कर सुनाऊँगा।"),
}
# Scripts that settle the language without statistics.
_SCRIPTS = (
    ("ja", re.compile(r"[\u3040-\u30ff]")),
    ("ko", re.compile(r"[\uac00-\ud7af\u1100-\u11ff]")),
    ("zh", re.compile(r"[\u4e00-\u9fff]")),
    ("hi", re.compile(r"[\u0900-\u097f]")),
)
_CYRILLIC = re.compile(r"[\u0400-\u04ff]")
_detectors = {}
_lock = threading.Lock()


def _detector(codes):
    from lingua import IsoCode639_1, LanguageDetectorBuilder
    with _lock:
        if codes not in _detectors:
            _detectors.clear()  # each set holds its own language models
            _detectors[codes] = LanguageDetectorBuilder.from_iso_codes_639_1(
                *(getattr(IsoCode639_1, c.upper()) for c in codes)).build()
        return _detectors[codes]


def detect(text, codes, default=None):
    """The language of text, chosen from codes. default wins when the text is unclear."""
    codes = tuple(c for c in LANGUAGES if c in codes) or ("en",)
    default = default if default in codes else codes[0]
    for code, script in _SCRIPTS:
        if code in codes and script.search(text):
            return code
    cyrillic = bool(_CYRILLIC.search(text))
    codes = tuple(c for c in codes if c not in ("ja", "ko", "zh", "hi") and (c in ("uk", "ru")) == cyrillic)
    if not codes:
        return default
    if len(codes) == 1:
        return codes[0]
    scores = _detector(codes).compute_language_confidence_values(text)
    best = scores[0]
    # Titles and names are too short to judge, so they follow the whole reply.
    words = len(re.findall(r"[^\W\d_]+", text))
    if default in codes and (words <= 3 and best.value < 0.95 or best.value < 0.6):
        return default
    return best.language.iso_code_639_1.name.lower()
