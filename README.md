<p align="center">
  <img src="assets/kothok-mascot.png" width="200" alt="Kothok mascot">
  <!-- was: <img src="assets/kothok.png" width="110" alt="Kothok logo"> -->
</p>

<h1 align="center">কথক · Kothok</h1>

<p align="center">
  <b>Windows-এর জন্য অফলাইন বাংলা + English ভয়েস টাইপিং</b><br>
  যেকোনো অ্যাপে শর্টকাট চেপে কথা বলুন — লেখা নিজে থেকেই বসে যাবে।
</p>

<p align="center">
  <a href="https://github.com/itrabbi24/kothok/releases/latest"><img alt="Release" src="https://img.shields.io/github/v/release/itrabbi24/kothok?color=0f9d58"></a>
  <a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-006a4e"></a>
  <img alt="Windows 10/11" src="https://img.shields.io/badge/Windows-10%20%7C%2011-0d1210">
</p>

<p align="center">
  <a href="https://github.com/itrabbi24/kothok/releases/latest/download/Kothok-Setup.exe"><b>⬇ ডাউনলোড করুন (Kothok-Setup.exe)</b></a>
  &nbsp;·&nbsp; <a href="https://github.com/itrabbi24/kothok/releases/latest/download/Kothok-portable.zip">Portable zip</a>
  &nbsp;·&nbsp; <a href="https://kothok.vercel.app/kothok-demo.mp4">▶ ভিডিও দেখুন</a>
</p>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="website/public/screenshot-dark.png">
    <img src="website/public/screenshot-light.png" width="680" alt="Kothok settings window">
  </picture>
</p>

---

## 🆕 v2.11.1 — আরও স্মার্ট বাংলা টাইপিং

- **নিজের শব্দ শেখে:** যে শব্দ বেশি লেখেন বা ভয়েসে বলেন, সাজেশনে সেটাই আগে আসে। অভিধানে নেই এমন নামও একবার লিখলেই মনে রাখে।
- **Avro-র সাথে আর ঝামেলা নেই:** Avro / OpenBangla চালু থাকলে কথকের বাংলা টাইপিং সরে দাঁড়ায়, F12 Avro-ই পায়। ভয়েস টাইপিং আগের মতোই চলে।
- **সাজেশন লেখার ঠিক নিচে:** Chrome, Edge, Word, নতুন Notepad-এও কার্সরের নিচে দেখায়।
- **F12 চাপলে আর popup নেই** — বাংলা / EN floating bar-এই দেখা যায়।

## 🆕 v2.11 — নতুন Installer আর আপডেট নোটিফিকেশন

<p align="center"><img src="website/public/features/installer.png" width="560" alt="Kothok installer"></p>

- **Kothok-Setup.exe** — Next চাপলেই ইনস্টল, admin লাগে না। Start menu / Desktop আইকন, চাইলে Windows-এর সাথে চালু।
- নতুন ভার্সন এলে **Windows নোটিফিকেশন** আর tray মেনুতে **Update now** — এক ক্লিকে আপডেট (না চাপলে ফাঁকা সময়ে নিজে থেকেই)।
- নতুন mascot আর ডেমো ভিডিও: [kothok.vercel.app](https://kothok.vercel.app/#video)

## নতুন কী এসেছে (v2.10)

<table>
<tr>
<td width="50%" valign="top">

### Avro-র মতো floating bar
ছোট্ট bar-এ শুধু **বাংলা / EN** আর **মাইক**। bar-এ **right-click** করলে মেনু খোলে:
- বাংলা টাইপিং আর সাজেশনের সুইচ
- কোন কী দিয়ে বাংলা চালু হবে (F12, Ctrl+Space…)
- bar কোথায় থাকবে
- সেটিংস, **Minimize to tray**, Exit

টেনে যেকোনো জায়গায় রাখুন। taskbar-এ টেনে ফেলে দিলেও tray-তে চলে যায়।

</td>
<td width="50%" align="center"><img src="website/public/features/bar-menu.png" width="260" alt="Floating bar and right-click menu"></td>
</tr>
<tr>
<td width="50%" valign="top">

### Hotwords + Text shortcuts
**My words** বাটনে তিনটা ট্যাব:
- **Hotwords** — নিজের নাম, কোম্পানি, বিশেষ শব্দ। কথা বলার সময় এগুলো বেশি গুরুত্ব পায়, কাছাকাছি শোনালেও ঠিক বানানে বসে (`কতক` → `কথক`, `rotex it` → `Rotexit`)।
- **Text shortcuts** — `;addr` লিখে Space চাপলেই পুরো ঠিকানা, `;mail` দিলে ইমেইল। যেকোনো অ্যাপে, বাংলা বা English মোডে। বললেও কাজ করে।
- **Word fixes** — আগের মতোই `ভুল = সঠিক`।

</td>
<td width="50%" align="center"><img src="website/public/features/my-words.png" width="380" alt="My words dialog"></td>
</tr>
<tr>
<td width="50%" valign="top">

### অডিও ফাইল → লেখা
**File → text** বাটন (বা tray মেনু) থেকে ফাইল বেছে দিন — WhatsApp ভয়েস মেসেজ (`.opus`), `mp3`, `wav`, `ogg`, `flac`। কথক পুরোটা শুনে লিখে দেবে, অফলাইনেই। লম্বা রেকর্ডিং টুকরো করে লেখে, কতটা হলো দেখায়; শেষে **Copy** বা **Save .txt**।

`m4a` / `mp4`-এর জন্য পিসিতে ffmpeg থাকতে হবে।

</td>
<td width="50%" align="center"><img src="website/public/features/file-text.png" width="380" alt="Audio file to text window"></td>
</tr>
</table>

এছাড়া: পুরনো ভার্সনের (Bangla Voice to Text) Startup shortcut থেকে লগইনের সময় দুটো অ্যাপ চালু হয়ে যেত — এখন কথক নিজেই সেটা বন্ধ করে দেয়।

---

## কথক কী?

কথক একটা ছোট্ট Windows অ্যাপ, যেটা system tray-তে বসে থাকে। Word, Chrome, WhatsApp, Facebook, VS Code — যেখানেই কার্সর থাকুক, শর্টকাট (ডিফল্ট **Alt+R**) চেপে ধরে কথা বলুন, ছেড়ে দিন। আপনার কথা লেখা হয়ে ঠিক সেখানেই বসে যাবে।

> "আমি আজকে **I want to make a coffee**" — বাংলা অংশ বাংলায়, English অংশ English-এ লেখা হবে।

### মূল বৈশিষ্ট্য

- **১০০% অফলাইন** — ইন্টারনেট, ক্লাউড বা কোনো API লাগে না। আপনার ভয়েস কখনো আপনার পিসির বাইরে যায় না।
- **Avro-র মতো বাংলা টাইপিং (নতুন, v2.9)** — **F12** চাপুন, ইংরেজি অক্ষরে লিখুন: `ami` → আমি, `somossa` → সমস্যা। ডিকশনারি থেকে শব্দ সাজেশন আসে, **↑ ↓** দিয়ে অন্য শব্দ বাছাই করুন — কোনটা বাছলেন তা মনে রাখে। উপরে ডানে ছোট একটা floating bar থাকে (বাংলা / EN সুইচ আর মাইক), যেখানে খুশি টেনে রাখা যায়।
- **নতুন floating bar (v2.10)** — লাইট/ডার্ক থিমের সাথে মিলে যায়, টানলে মসৃণভাবে সরে। bar-এ **right-click** করলে Avro-র মতো মেনু: বাংলা টাইপিং আর সাজেশন চালু/বন্ধ, Bangla key, bar-এর জায়গা, সেটিংস, **Minimize to tray**। bar-টা টেনে taskbar-এ ছেড়ে দিলেও tray-তে চলে যায়; ফেরাতে tray আইকনে right-click → *Show typing bar*।
- **Hotwords আর Text shortcuts (v2.10)** — নিজের শব্দ ঠিক বানানে আসে; `;addr` + Space → পুরো ঠিকানা।
- **অডিও ফাইল থেকে লেখা (v2.10)** — WhatsApp ভয়েস মেসেজ, mp3, wav, flac → লেখা।
- **ইনস্টলার বা portable** — `Kothok-Setup.exe` দিয়ে সাধারণ অ্যাপের মতো ইনস্টল করুন (admin লাগে না, Start menu-তে আসে, Uninstall করা যায়), অথবা portable zip খুলে চালান।
- **বাংলা + English মিশিয়ে** বলা যায়, অথবা শুধু বাংলার জন্য দ্রুত মোড।
- **Hold-to-talk** অথবা **Press to start/stop** — দুই রকম মোড।
- **নিজের মতো শর্টকাট** সেট করা যায়।
- **Silent auto update** — GitHub-এ নতুন ভার্সন এলে অ্যাপ নিজে থেকে চুপচাপ আপডেট হয়ে যায় (নিচে বিস্তারিত)।
- **লাইভ popup** — কথা বলার সময় ছোট একটা popup-এ সাউন্ড বার নড়ে; popup-টা স্ক্রিনের কোথায় থাকবে তা নিজেই ঠিক করতে পারবেন।
- **লাইট / ডার্ক / সিস্টেম থিম**।
- **Word fixes (নিজের শব্দ তালিকা)** — যে নাম বা শব্দ বারবার ভুল আসে, `ভুল = সঠিক` লিখে রাখুন; প্রতিটা লেখায় নিজে থেকে ঠিক হয়ে যাবে।
- **মুখে বলে যতিচিহ্ন** — "দাঁড়ি", "কমা", "প্রশ্নবোধক", "নতুন লাইন" (বা English-এ "comma", "full stop", "question mark", "new line") বললে সেই চিহ্ন বসে যায়।
- **বাংলা বা English সংখ্যা** — সব সংখ্যা ০-৯ বা 0-9-এ লেখার অপশন।
- **History** — সব লেখা সেভ থাকে (`history.json`); খুঁজে বের করে এক ক্লিকে কপি করা যায়। চাইলে বন্ধ রাখা যায়।
- **Esc চাপলে বাতিল** — কথা বলার মাঝে ভুল হলে Esc চাপুন, কিছুই লেখা হবে না।
- **শব্দের হিসাব** — আজ আর মোট কত শব্দ বলেছেন, উইন্ডোর নিচে দেখা যায়।
- **সবসময় রেডি** — পিসি চালু, sleep থেকে ফেরা বা লক খোলার পরেও শর্টকাট কাজ করে; মাইক খুলতে না পারলে নিজে থেকে আবার খোঁজে।
- Windows-এর সাথে চালু হওয়ার অপশন, শব্দ দিয়ে ফিডব্যাক, শেষ লেখা কপি করার অপশন।

## ব্যবহার করার নিয়ম

1. [Releases](https://github.com/itrabbi24/kothok/releases/latest) পেজ থেকে **`Kothok-Setup.exe`** ডাউনলোড করে চালান (~১৯০ MB, ভয়েস মডেল ও ডিকশনারিসহ)। Admin লাগে না; `%LOCALAPPDATA%\Programs\Kothok`-এ ইনস্টল হয়।
   - Portable চাইলে **`Kothok-portable.zip`** নিয়ে যেকোনো ফোল্ডারে extract করুন, যেমন `D:\Kothok` (Program Files-এ নয় — তাহলে auto update কাজ করবে না)।
2. Kothok চালান (Start menu থেকে)। প্রথমবার সেটিংস উইন্ডো খুলবে।
3. উইন্ডো বন্ধ করলে অ্যাপ tray-তে চলে যায় (ঘড়ির পাশে সবুজ টাইলের উপর লাল সূর্য আর মাইক)।
4. যেকোনো লেখার জায়গায় ক্লিক করুন → **Alt+R চেপে ধরে কথা বলুন → ছেড়ে দিন।**

> Windows SmartScreen "Windows protected your PC" দেখালে **More info → Run anyway** চাপুন। (exe-টা code-signed না, তাই এই সতর্কবার্তা আসে।)

### Tray icon-এর মানে

| আইকন | অবস্থা |
|---|---|
| লাল সূর্য | প্রস্তুত (Ready) |
| সাদা বৃত্তসহ লাল | শুনছে (Listening) |
| হলুদ | লিখছে (Transcribing) |
| ধূসর | সমস্যা — সেটিংস/লগ দেখুন |

Tray icon-এ right-click করলে পাবেন: dictation চালু/বন্ধ, শেষ লেখা কপি, engine, mode, শর্টকাট pause, sound, Start with Windows, Popup position, Theme, Auto update, log ফাইল, Exit।

### সেটিংস

| সেটিং | কাজ |
|---|---|
| **Shortcut** | "Change shortcut" চেপে নতুন কী-কম্বিনেশন চাপুন (Esc = বাতিল) |
| **Mode** | Hold to talk (চেপে ধরে বলা) / Press to start-stop (একবার চাপলে শুরু, আবার চাপলে শেষ) |
| **Engine** | *Bangla + English* (ডিফল্ট) / *Bangla only (fast)* |
| **Microphone** | কোন মাইক ব্যবহার হবে |
| **Theme** | Light (ডিফল্ট) / Dark / System — Windows-এর থিমের সাথে মিলিয়ে |
| **Popup** | কথা বলার সময় ছোট popup-টা কোথায় দেখাবে: নিচে মাঝখানে, ডানে ঘড়ির উপরে, বাম কোণে, বা উপরে মাঝখানে |
| **Digits** | সংখ্যা যেমন বলা হয়েছে / সব বাংলা ০-৯ / সব English 0-9 |
| **Voice punctuation** | "দাঁড়ি" → । , "কমা" → , , "প্রশ্নবোধক" → ? , "বিস্ময়সূচক" → ! , "কোলন", "সেমিকোলন", "হাইফেন", "নতুন লাইন", "নতুন অনুচ্ছেদ" |
| **Save dictation history** | লেখাগুলো `history.json`-এ রাখা হবে কিনা (History বাটনে খুঁজে কপি করা যায়) |
| **বাংলা টাইপিং** | On/off key (F12 / Ctrl+Space / Ctrl+Alt+B / Off), floating bar-এর জায়গা (অথবা Hidden), ডিকশনারি সাজেশন চালু/বন্ধ |
| **Insert by** | *Paste* (দ্রুত, ক্লিপবোর্ড আগের মতো ফিরিয়ে দেয়) / *Type characters* (যেখানে paste চলে না) |

সেটিংস `Kothok.exe`-এর পাশেই `config.json`-এ সেভ থাকে, তাই ফোল্ডার কপি করলে সেটিংসও সাথে যায়।

### টিপস

- এক বাক্যের মাঝে English শব্দ থাকলে, English অংশের আগে-পরে একটু থামুন — তাহলে সেটা English অক্ষরে লেখা হবে।
- শান্ত জায়গায় আর মাইক মুখের কাছে রাখলে ফল সবচেয়ে ভালো আসে।
- কোনো অ্যাপে paste কাজ না করলে Settings → Insert by → **Type characters** দিন।

### সিস্টেম রিকোয়ারমেন্ট

Windows 10/11 (64-bit) · ৪ GB+ RAM (৮ GB হলে ভালো) · মাইক্রোফোন · প্রায় ৪০০ MB জায়গা

## অটো আপডেট কীভাবে কাজ করে

- অ্যাপ চালু হওয়ার কিছুক্ষণ পর, তারপর প্রতি ৬ ঘণ্টায় একবার GitHub-এ সর্বশেষ release চেক করে।
- নতুন ভার্সন পেলে শুধু অ্যাপের অংশটুকু (`Kothok-update.zip`, ভয়েস মডেল ছাড়া) ব্যাকগ্রাউন্ডে নামায়।
- আপনি অন্তত ২ মিনিট dictation না করলে তবেই অ্যাপ নিজেকে বন্ধ করে, নতুন ফাইল বসায় আর আবার চালু হয় — কয়েক সেকেন্ড লাগে।
- আপনার `config.json` আর `models` ফোল্ডারে কখনো হাত দেয় না।
- এই চেকটাই অ্যাপের একমাত্র ইন্টারনেট ব্যবহার। ভয়েস বা লেখা কোথাও পাঠানো হয় না। চাইলে tray মেনু থেকে **Auto update** বন্ধ রাখতে পারেন।
- ফোল্ডারে লেখার অনুমতি না থাকলে (যেমন Program Files) auto update নিজে থেকেই বন্ধ থাকে।

## Developer-দের জন্য

Python 3.12+ লাগবে।

```powershell
.\setup.ps1             # .venv বানায় আর প্যাকেজ ইনস্টল করে
.\download-model.ps1    # ভয়েস মডেল নামায় (বাংলা ~90 MB + ভাষা চেনার মডেল ~160 MB)
.\run.ps1               # সোর্স থেকে চালায়
.\build-portable.ps1    # dist\Kothok\Kothok.exe, dist\Kothok-portable.zip, dist\Kothok-update.zip
```

### প্রজেক্টের গঠন

```
app.py               পুরো অ্যাপ: কীবোর্ড হুক, অডিও, স্পিচ ইঞ্জিন, paste/type, overlay, tray, সেটিংস UI, আপডেটার
Kothok.spec          PyInstaller বিল্ড কনফিগ
version_info.txt     exe-এর ভার্সন তথ্য
build-portable.ps1   portable বিল্ড + zip
download-model.ps1   মডেল ডাউনলোড
assets/              লোগো (SVG/PNG/ICO), tools/make_assets.py দিয়ে বানানো
legacy/              পুরোনো v1 কোড, রেফারেন্সের জন্য রাখা
```

### কীভাবে কাজ করে

- **শর্টকাট:** Windows low-level keyboard hook (`WH_KEYBOARD_LL`)। শর্টকাটটা অন্য অ্যাপে পৌঁছায় না।
- **Bangla only:** [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx)-এর streaming zipformer বাংলা মডেল — কথা বলার সময়েই লাইভ প্রিভিউ দেখায়।
- **Bangla + English:** রেকর্ডিং থামার জায়গাগুলোতে টুকরো করা হয়, প্রতিটা টুকরোর ভাষা whisper base মডেল দিয়ে চেনা হয়। English হলে English লেখা, না হলে বাংলা মডেল দিয়ে আবার লেখা হয়।
- **লেখা বসানো:** ক্লিপবোর্ড দিয়ে Ctrl+V, তারপর আগের ক্লিপবোর্ড ফিরিয়ে দেওয়া; অথবা Unicode অক্ষর একটা একটা করে টাইপ।

### নতুন ভার্সন রিলিজ করা

1. `app.py`-তে `VERSION` আর `version_info.txt` আপডেট করুন।
2. `.\build-portable.ps1` চালান।
3. GitHub-এ `vX.Y.Z` ট্যাগ দিয়ে নতুন release বানান, আর **ঠিক এই নামে** দুটো ফাইল দিন:
   - `Kothok-portable.zip` — নতুন ইউজারদের জন্য (মডেলসহ)
   - `Kothok-update.zip` — অটো আপডেটারের জন্য (মডেল ছাড়া)

   বা `gh` CLI দিয়ে:
   ```powershell
   gh release create v2.6.1 dist\Kothok-portable.zip dist\Kothok-update.zip --title "Kothok v2.6.1" --notes "..."
   ```
4. যাদের পিসিতে Kothok চলছে, তারা কয়েক ঘণ্টার মধ্যে নিজে থেকেই আপডেট পেয়ে যাবে।

## অবদান রাখুন

Issue বা Pull Request সবসময় স্বাগত। বাগ রিপোর্ট করার সময় tray → **Open log file** থেকে `app.log`-এর শেষ অংশ দিলে খুঁজে বের করা সহজ হয়।

## কৃতজ্ঞতা ও লাইসেন্স

- স্পিচ রিকগনিশন: [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx) (Apache-2.0), বাংলা zipformer আর whisper base মডেল sherpa-onnx-এর release থেকে নেওয়া।
- UI: [customtkinter](https://github.com/TomSchimansky/CustomTkinter), tray: [pystray](https://github.com/moses-palmer/pystray)।
- বাংলা টাইপিং: [avro.py](https://github.com/hitblast/avro.py) (MIT, Avro Phonetic নিয়ম); শব্দ সাজেশনের ডিকশনারি ও pattern [OpenBangla/upodesh](https://github.com/OpenBangla/upodesh) (MIT) থেকে — `dict/` ফোল্ডারে, লাইসেন্স `dict/LICENSE-upodesh.txt`। Avro Keyboard-এর নির্মাতা OmicronLab-কে ধন্যবাদ।
- ইনস্টলার: [Inno Setup](https://jrsoftware.org/isinfo.php)।

কথক [MIT License](LICENSE)-এর অধীনে ওপেন সোর্স।

<p align="center">Developed by <a href="https://rotexit.com">rotexit.com</a></p>
