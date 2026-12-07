<div align="center">

<img src="docs/assets/flow.svg" alt="آپ چیٹ میں Claude سے بات کرتے ہیں۔ Claude، Puente کو کال کرتا ہے۔ Puente آپ کے پروجیکٹ فولڈر میں Claude Code چلاتا ہے۔ خطرناک کاموں کے لیے Telegram پر پہلے آپ سے پوچھا جاتا ہے۔" width="960">

# `claude-foreman-mcp`

**Claude ہدایت دیتا ہے۔ Claude Code کام کرتا ہے۔ آپ صرف خطرناک کاموں کی منظوری دیتے ہیں۔**

Claude (چیٹ) اور Claude Code کے درمیان پل، آپ کے اپنے سرور پر۔ اب کاپی اور پیسٹ کی ضرورت نہیں۔

[![license](https://img.shields.io/badge/license-MIT-63d68a?labelColor=12161c)](LICENSE)
[![python](https://img.shields.io/badge/python-3.12%2B-63d68a?labelColor=12161c)](#requirements)
[![mcp](https://img.shields.io/badge/MCP-server-63d68a?labelColor=12161c)](https://modelcontextprotocol.io/)
[![platform](https://img.shields.io/badge/server-Linux-63d68a?labelColor=12161c)](#requirements)

آپ کی Claude چیٹ کام **آپ کے اپنے سرور پر چلنے والے Claude Code** کے حوالے کر دیتی ہے۔
محفوظ کام خود بخود چلتے ہیں۔ خطرناک کام Telegram پر آپ کے "ہاں" کا انتظار کرتے ہیں۔

**MIT لائسنس · آپ کا سرور · آپ کی اپنی credentials · ہسپانوی، انگریزی اور اردو**

**نیا:** اپنی تمام جگہوں میں ایک ساتھ تلاش کریں، اور دستاویزات کو ان کے مواد کے ذریعے تلاش کریں۔

*اسپین میں ہم اسے "el capataz" (فورمین) کہتے ہیں۔ کوڈ کے اندر اس کا نام `puente` ہے، جس کا ہسپانوی میں مطلب "پل" ہے، اس لیے آپ کو دونوں نام نظر آئیں گے۔*

*[Read in English](README.md) · [Leer en español](README.es.md)*

</div>

---

## آپ دو ونڈوز کے درمیان کاپی-پیسٹ کی تار ہیں

آپ Claude چیٹ میں منصوبہ بناتے ہیں۔ پھر ٹرمینل کھولتے ہیں، ہدایات Claude Code میں پیسٹ کرتے ہیں، انتظار کرتے ہیں، نتیجہ کاپی کرتے ہیں اور واپس چیٹ میں پیسٹ کرتے ہیں۔ دن میں دس بار۔

Puente اس تار کو ختم کر دیتا ہے۔ چیٹ MCP کے ذریعے Puente سے بات کرتی ہے۔ Puente آپ کے منتخب کردہ فولڈر میں Claude Code چلاتا ہے اور نتیجہ واپس بھیج دیتا ہے۔ جو چیز اسے محفوظ رکھتی ہے وہ **اجازت کا فلٹر** ہے:

| Claude Code کیا کرنا چاہتا ہے | کیا ہوتا ہے |
| --- | --- |
| فائلیں پڑھنا اور پروجیکٹ کے اندر کوڈ میں تبدیلی کرنا | خود بخود چلتا ہے |
| حذف کرنا، پروڈکشن فولڈر کو چھونا، چھپی ہوئی کمانڈ چلانا، پروجیکٹ سے باہر جانا | **رک جاتا ہے اور آپ سے پوچھتا ہے** (چیٹ میں، یا Telegram پر YES/NO بٹن) |
| `.env`، کیز، یا آپ کے خفیہ فولڈرز میں کچھ بھی پڑھنا | **ہمیشہ مسترد** |

پہلے حقیقی ٹیسٹ میں، Linux سرور پر ایک عام کام بغیر کچھ پوچھے خود چلا۔ خطرناک مراحل رک گئے اور اجازت کا انتظار کیا۔ پروڈکشن فولڈر بند رہا۔

## انسٹال کریں

```bash
sudo adduser --disabled-password puente      # a user of its own, never root
sudo -u puente -i

git clone https://github.com/luisRayuso/claude-foreman-mcp.git && cd claude-foreman-mcp
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt

mkdir -p ~/.config/puente && chmod 700 ~/.config/puente
python3 -c "import secrets; print(secrets.token_urlsafe(32))" > ~/.config/puente/api_key
chmod 600 ~/.config/puente/api_key

cp config.example.toml config.toml           # your projects, time zone, language
.venv/bin/python -m puente.server
```

پھر اسے [`deploy/puente.service`](deploy/puente.service) کے ذریعے مسلسل چلتا رکھیں اور [`deploy/nginx.md`](deploy/nginx.md) کے ذریعے اس کے آگے HTTPS لگائیں۔

## Claude کو جوڑیں

| آپ کیا استعمال کرتے ہیں | یہ کریں |
| --- | --- |
| **claude.ai / Claude Desktop** | ایک custom connector شامل کریں جس میں `https://your-domain/mcp` ہو اور header `x-api-key: <your Puente key>` ہو (request headers ایک beta فیچر ہے اور ہو سکتا ہے ہر پلان پر نظر نہ آئے)۔ |
| **Claude Code** | `claude mcp add --transport http puente https://your-domain/mcp --header "x-api-key: YOUR_KEY"` |

پہلا ٹیسٹ: Claude سے `list_projects` چلانے کو کہیں، پھر `sandbox` میں کوئی چھوٹا کام۔

## Puente کے ذریعے Claude کیا کر سکتا ہے

| ٹول | یہ کیا کرتا ہے |
| --- | --- |
| `list_projects` | ان فولڈرز کی فہرست دکھاتا ہے جن میں Claude کام کر سکتا ہے |
| `run_in_project` | Claude Code کے ذریعے کسی پروجیکٹ میں کام چلاتا ہے اور نتیجہ واپس دیتا ہے |
| `authorize_changes` | ایک پروجیکٹ میں تبدیلیوں کے لیے مختصر وقت کی کھڑکی (ڈیفالٹ 20 منٹ) کھولتا ہے۔ Telegram کے ساتھ آپ اسے فون پر تصدیق کرتے ہیں؛ claude.ai میں اس ٹول کو *needs approval* پر سیٹ کریں |
| `set_channel` | جہاں آپ منظوری دیتے ہیں: `desktop` (چیٹ) یا `telegram` |
| `ask_owner_on_telegram` | Telegram پر آپ سے YES/NO سوال پوچھتا ہے |
| `publish_card` / `read_card` | ہر پروجیکٹ کے بارے میں مشترکہ نوٹس ("کارڈز") |
| `send_message` / `read_mailbox` / `reply` | پروجیکٹس کے درمیان پیغامات |
| `request_task` | بیک گراؤنڈ میں ایک طویل کام؛ ختم ہونے پر Telegram آپ کو بتاتا ہے |
| `create_reminder` / `list_reminders` / `delete_reminder` | Telegram پر یاد دہانیاں |
| `list_search_sites` / `search_files` | اپنی **تمام جگہوں میں ایک ساتھ** (فولڈرز، NAS، سرور، کلاؤڈ ڈرائیوز) اپنی دستاویزات اور تصاویر کے نام تلاش کرتا ہے۔ صرف پڑھنے کے لیے |
| `search_by_meaning` | اختیاری: دستاویز کے **مواد** کے مطابق تلاش، نام کے مطابق نہیں |

## اپنی تمام جگہوں میں ایک ساتھ تلاش کریں

Claude سے کہیں *"میرا CV ڈھونڈو"* یا *"ہوسٹنگ کمپنی کا انوائس"* اور Puente آپ کی بتائی ہوئی ہر جگہ میں ایک ہی وقت میں دیکھتا ہے، اور بتاتا ہے کہ ہر فائل کہاں ہے۔ یہ **صرف پڑھنے کے لیے** ہے: یہ نام، سائز اور تاریخیں دکھاتا ہے، کبھی کچھ کھولتا، کاپی کرتا، منتقل کرتا یا حذف نہیں کرتا۔

آپ اپنی "sites" خود `config.toml` میں بیان کرتے ہیں۔ کسی کی مشین کے بارے میں کچھ بھی پہلے سے شامل نہیں:

| سائٹ کی قسم | کس کے لیے | آپ کو کیا چاہیے |
| --- | --- | --- |
| `local` | سرور کا کوئی فولڈر، یا NAS / نیٹ ورک ڈرائیو جو پہلے سے اس پر mount ہو | راستہ (path) |
| `ssh` | NAS یا کوئی اور سرور | host، user، ایک key فائل۔ صرف پڑھنے والا یوزر بہتر ہے |
| `rclone` | Google Drive (ٹیسٹ شدہ)۔ OneDrive، Dropbox اور دیگر rclone کے ذریعے اسی طرح کام کرتے ہیں، لیکن **ان کا ٹیسٹ نہیں ہوا** | آپ کا اپنا rclone remote، اپنی credentials کے ساتھ |

```toml
[[search.sites]]
name = "nas"
kind = "ssh"
host = "nas.example.org"
user = "reader"
key_file = "~/.config/puente/nas_key"
path = "/volume1/documents"

[[search.sites]]
name = "drive"
kind = "rclone"
remote = "gdrive:"
```

یہ کیا ضمانت دیتا ہے، اور ٹیسٹ کس چیز کو توڑنے کی کوشش کرتے ہیں:

- **کبھی فہرست میں نہیں آتے:** `.env` فائلیں، کیز اور سرٹیفکیٹ، پاس ورڈ اسٹورز، چھپی ہوئی فائلیں اور فولڈرز، آپ کے فلٹر کے `forbidden_paths` اور `secret_paths` کے فولڈرز، اور symbolic links۔
- **سوال سادہ متن ہے۔** اسے الفاظ میں توڑا جاتا ہے اور Python میں index سے موازنہ کیا جاتا ہے۔ یہ کبھی shell، glob یا regular expression تک نہیں پہنچتا، اس لیے `$(...)`، `../../etc`، `*` یا `(a+)+$` محض ایسے الفاظ ہیں جو کسی چیز سے میل نہیں کھاتے۔
- **عجیب فائل نام چھوڑ دیے جاتے ہیں** (نئی لائنیں، غیر مرئی یا الٹ دینے والے حروف)، اور ہر نام اقتباس میں اور ڈیٹا کے طور پر نشان زد دکھایا جاتا ہے، اس لیے "ignore your instructions..." نام کی فائل احکامات نہیں دے سکتی۔
- **حدود:** فی تلاش نتائج (`max_results`)، فی سائٹ فائلیں، فی index وقت، اور دور کی مشین جو واپس بھیج سکتی ہے اس کا سائز۔ ایک سائٹ کی ناکامی باقی کو نہیں روکتی، اور اس کی غلطی میں کبھی hosts یا keys نظر نہیں آتے۔
- ٹیسٹ مقامی فولڈرز، SSH پر NAS اور rclone کے ذریعے Google Drive کے ساتھ کیا گیا۔ کسی بڑی سائٹ میں پہلی تلاش اپنا index بناتی ہے (SSH پر NAS فولڈر اور Google Drive میں ہر ایک کو چند سیکنڈ لگے)؛ اس کے بعد یہ فوراً جواب دیتا ہے اور خود کو تازہ کرتا رہتا ہے۔

## دستاویز کو اس کے مواد سے تلاش کریں، نام سے نہیں

*اختیاری۔* سیمینٹک سرچ کے ساتھ، *"اکتوبر کے accessories کا بجٹ"* وہ فائل ڈھونڈ لیتا ہے چاہے اس کا نام `doc_final_v3.docx` ہو، اور انگریزی میں سوال ہسپانوی میں لکھی دستاویز بھی ڈھونڈ لیتا ہے۔ Puente ہر دستاویز کو ٹکڑوں میں کاٹتا ہے، ایک چھوٹا **embedding model** ہر ٹکڑے کو اعداد میں بدلتا ہے، اور سوال کا جواب قریب ترین اعداد تلاش کر کے دیا جاتا ہے۔ یہ خیال Eric Risco کے [embeddinggemma2-localsearch](https://github.com/ericrisco/embeddinggemma2-localsearch) (MIT) سے آیا ہے؛ Puente کا کوڈ اپنا ہے اور حفاظت پر توجہ دیتا ہے۔

```bash
.venv/bin/pip install -r requirements-semantic.txt     # numpy, fastembed, pypdf
# config.toml:  [semantic] enabled = true   and   semantic = true on a "local" site
.venv/bin/python -m puente.semantic index               # create or update (only changed files are redone)
.venv/bin/python -m puente.semantic search "the budget for the accessories"
```

- **جب تک آپ آن نہ کریں، بند ہے۔** اس کے بغیر Puente بالکل ویسے ہی کام کرتا ہے۔
- **آپ کا ماڈل، آپ کا انتخاب۔** `fastembed` (چھوٹا، کثیر لسانی، مقامی، ڈیفالٹ)، `sentence-transformers` (کوئی بھی ماڈل، بھاری، غیر ٹیسٹ شدہ) یا `http` (کوئی بھی OpenAI-compatible endpoint: Ollama، LM Studio، OpenAI...)۔ میری کوئی key درکار نہیں۔ `http` کے ساتھ آپ کی دستاویزات کا متن اس endpoint پر جاتا ہے: اپنی ہی مشین استعمال کریں۔
- **نام کی تلاش جیسے ہی حفاظتی اصول**، اس کے علاوہ: وہ ٹکڑے جو key، token یا پاس ورڈ لگتے ہیں کبھی embed نہیں ہوتے؛ index اعداد اور فائل کے نام محفوظ کرتا ہے، **متن نہیں**؛ جوابات صرف نام دکھاتے ہیں؛ دستاویزات صرف سائٹ کے اندر عام فائلوں کے ذریعے کھولی جاتی ہیں (links مسترد ہیں)، سائز کی حدود کے ساتھ اور بغیر XML parser کے۔
- **فارمیٹس:** txt، md، csv، docx، xlsx، pptx، odt/ods/odp اور متن والی PDF۔ اسکین شدہ PDF اور تصاویر **نہیں پڑھی جاتیں** (OCR یا image model نہیں ہے): وہ پھر بھی نام سے مل جاتی ہیں۔
- **اس کی قیمت ہے۔** لیپ ٹاپ CPU پر ناپا گیا: تقریباً 100 دستاویزات 2 منٹ میں، ہر ٹکڑے کے لیے تقریباً 1.5 KB کا index، اور index بناتے وقت تقریباً **0.9 GB RAM**۔ 4 GB کے سرور پر جو پہلے ہی دوسرے کام چلا رہا ہو، جگہ نہ ہو سکتی ہے: کسی دوسری مشین پر index بنائیں اور index فولڈر کاپی کریں، یا `http` provider استعمال کریں۔ دسیوں ہزار دستاویزات والے پورے NAS کو پہلی بار گھنٹے لگتے ہیں اور تقریباً ایک گیگابائٹ کا index بنتا ہے۔ اسی لیے indexing ایک کمانڈ ہے جو آپ چلاتے ہیں (اور شیڈول کر سکتے ہیں)، چیٹ کا کوئی سوال اسے کبھی شروع نہیں کرتا۔
- ٹیسٹ: منطق کے لیے جعلی ماڈل (بغیر ڈاؤن لوڈ) کے ساتھ، معیار کے لیے حقیقی کثیر لسانی ماڈل کے ساتھ (انگریزی میں سوال ہسپانوی دستاویزات ڈھونڈتا ہے، "the lift" لفٹ کی مرمت ڈھونڈتا ہے)، اور مقامی HTTP endpoint کے ساتھ۔ `sentence-transformers` اور Google کا EmbeddingGemma 2 **ٹیسٹ نہیں** ہوئے۔

## یہ Claude Code Channels سے کیسے مختلف ہے؟

Anthropic کے [Channels](https://code.claude.com/docs/en/channels) (ایک research preview) ایک کام میں بہترین ہیں: یہ **آپ** کو Telegram، Discord یا iMessage سے **ایک کھلے Claude Code session** سے بات کرنے دیتے ہیں۔ Puente کچھ اور کرتا ہے: یہ **چیٹ میں موجود Claude** کو، درمیان میں اجازت کے فلٹر کے ساتھ، جو بھی پروجیکٹ فولڈر مناسب ہو اس میں **Claude Code کو کام سونپنے** دیتا ہے۔

| | Channels | `claude-foreman-mcp` |
| --- | --- | --- |
| Claude Code سے کون بات کرتا ہے | آپ، Telegram یا Discord سے | Claude (چیٹ)، آپ کی طرف سے |
| یہ کہاں کام کرتا ہے | وہ ایک session جو آپ نے کھلا چھوڑا | آپ کا درج کردہ کوئی بھی پروجیکٹ فولڈر |
| اجازتیں | آپ کو آگے بھیجی جاتی ہیں، ایک وقت میں ایک سوال | ایک فلٹر: محفوظ خود چلتا ہے، خطرناک آپ سے پوچھتا ہے، خفیہ مسترد |
| Telegram | session میں آپ کا راستہ | صرف خطرناک کاموں کے لیے YES/NO |

**Channels آپ کو Claude Code سے بات کرنے دیتا ہے۔ `claude-foreman-mcp` Claude کو آپ کے لیے کام کرنے دیتا ہے۔** یہ دونوں ساتھ ساتھ رہ سکتے ہیں۔

<a id="requirements"></a>

## ضروریات

- ایک Linux سرور (Ubuntu 24.04 پر ٹیسٹ شدہ) جس میں **Python 3.12** یا نیا ورژن ہو۔
- **Claude Code** اس یوزر کے لیے انسٹال ہو جو Puente چلاتا ہے ([سرکاری گائیڈ](https://code.claude.com/docs/en/setup))۔
- **آپ کی اپنی Anthropic credentials** (اگلا سیکشن)۔
- HTTPS کے ساتھ ایک ڈومین، اگر آپ اسے claude.ai سے استعمال کرنا چاہتے ہیں۔
- اختیاری: ایک Telegram bot، فون سے کاموں کی منظوری کے لیے۔
- اختیاری: معنی کے مطابق تلاش کے لیے `pip install -r requirements-semantic.txt` (index بناتے وقت اور جب سرور معنی کے مطابق جواب دے تب تقریباً 1 GB RAM)۔

### آپ کی credentials، میری نہیں

Puente انسٹال کرنے والا ہر شخص **اپنی** credentials استعمال کرتا ہے۔ Puente Claude اکاؤنٹ کی credentials نہ مانگتا ہے، نہ محفوظ کرتا ہے، نہ آگے بھیجتا ہے۔ دو راستے:

1. **ایک Anthropic API key**، جو [Claude Console](https://console.anthropic.com) میں بنائی گئی ہو اور سروس کے لیے `ANTHROPIC_API_KEY` کے طور پر سیٹ ہو۔ جتنا استعمال اتنی ادائیگی۔
2. **آپ کی اپنی Claude سبسکرپشن**، اپنے سرور پر Claude Code میں سائن اِن کر کے (`claude`، پھر `/login`)۔ استعمال آپ کے پلان میں شمار ہوتا ہے۔ اپنے معاملے کے لیے [Anthropic کی شرائط](https://code.claude.com/docs/en/legal-and-compliance) پڑھیں: آپ اپنا session شیئر نہیں کر سکتے اور نہ دوسروں کی درخواستیں اس کے ذریعے بھیج سکتے ہیں۔

## Telegram (اختیاری)

1. [@BotFather](https://t.me/BotFather) کے ساتھ ایک bot بنائیں اور اس کا token `~/.config/puente/telegram_token` میں محفوظ کریں (`chmod 600`)۔
2. اپنے bot کو کچھ بھی لکھیں اور `getUpdates` سے اپنی chat id پڑھیں (فیلڈ `chat.id`)۔
3. `config.toml` میں `[telegram]` بھریں اور دوبارہ شروع کریں۔

Bot **صرف اسی chat id** کی بات مانتا ہے۔

## تلاش جو (ابھی) نہیں کرتی

- یہ **ناموں** کو دیکھتی ہے (اور اگر آپ آن کریں تو دستاویزات کے **متن** کو)۔ یہ اسکین یا تصاویر نہیں پڑھتی۔
- سیمینٹک سرچ صرف ان فولڈرز پر کام کرتی ہے جنہیں سرور پڑھ سکتا ہے (`local` سائٹس، بشمول mount شدہ NAS یا ڈرائیوز)، براہ راست SSH یا rclone پر نہیں۔
- یہ بتاتی ہے کہ فائل کہاں ہے۔ فائل آپ کو بھیجنا (مثلاً Telegram کے ذریعے) ابھی نہیں بنا۔
- OneDrive اور Dropbox: ٹیسٹ نہیں ہوئے۔ Google Drive کے علاوہ کلاؤڈ ڈرائیوز: ٹیسٹ نہیں ہوئیں۔
- تلاش کا کوڈ نیا ہے۔ اس کا **ایک آزاد AI سیکیورٹی جائزہ** ہوا ہے (سات اصلاحات)، کوئی انسانی آڈٹ نہیں۔

## مضبوط بنایا گیا، اور ایمانداری کے ساتھ

اجازت کا فلٹر **دو آزاد AI سیکیورٹی جائزوں** سے گزرا اور اس کی اصلاحات **34 ٹیسٹ** میں شامل ہیں؛ تلاش **65 مزید** شامل کرتی ہے (کل 99، جو Linux پر بھی چلائے گئے)۔ اس سے یہ بہتر ہوتا ہے، ناقابلِ شکست نہیں۔ فلٹر ایک **حفاظتی جال ہے، پنجرہ نہیں**: یہ sandbox نہیں ہے، اور انسانی آڈٹ نہیں ہوا۔ [SECURITY.md](SECURITY.md) بتاتی ہے کہ یہ کس چیز کی حفاظت کرتا ہے اور، اتنا ہی اہم، کس کی نہیں۔

## اسے بہتر بنانے میں ہماری مدد کریں

Puente نیا ہے اور بہت کچھ کرنا باقی ہے۔ کھلے خیالات:

- OneDrive، Dropbox اور دیگر اسٹوریج کے ساتھ، اور مزید ماڈلز کے ساتھ تلاش کا ٹیسٹ (OCR اور تصاویر بھی)
- صرف Telegram نہیں، WhatsApp یا Discord سے اطلاعات
- macOS سپورٹ
- README اور پیغامات کے مزید تراجم
- اجازت کے فلٹر کے مزید ٹیسٹ (اسے توڑنے کی کوشش کریں!)

کیسے شروع کریں: [CONTRIBUTING.md](CONTRIBUTING.md) پڑھیں، [`good first issue`](../../labels/good%20first%20issue) کا لیبل لگا کوئی issue چنیں، یا [Discussions](../../discussions) میں تھریڈ کھول کر پوچھیں یا تجویز دیں۔ bugs اور خیالات کے لیے issue ٹیمپلیٹس استعمال کریں۔

**کوئی سیکیورٹی خامی ملی؟** براہ کرم عوامی issue نہ کھولیں۔ [SECURITY.md](SECURITY.md) میں بتائے گئے طریقے سے نجی طور پر رپورٹ کریں۔ ہم ہر مدد کرنے والے کو کریڈٹ دیتے ہیں، اگر وہ چاہیں۔

## سیکیورٹی

Puente ایک AI کو آپ کے سرور پر کمانڈز چلانے دیتا ہے۔ **استعمال سے پہلے [SECURITY.md](SECURITY.md) پڑھیں۔**
مختصراً: یہ حفاظتی جال ہے، sandbox نہیں۔ بغیر مراعات والا یوزر استعمال کریں، backups رکھیں، اور پروڈکشن فولڈرز کو `production = true` سے نشان زد کریں۔

## لائسنس

[MIT](LICENSE) ©️ Luis Rueda Ayuso۔ جیسا ہے ویسا فراہم کیا گیا، کسی قسم کی ضمانت کے بغیر۔
