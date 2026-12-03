import Demo from "./demo";
import ReleaseInfo from "./release-info";
import ThemeSwitch from "./theme-switch";

const REPO = "https://github.com/itrabbi24/kothok";
const DOWNLOAD = `${REPO}/releases/latest/download/Kothok-Setup.exe`; // installer (v2.9+)
const PORTABLE = `${REPO}/releases/latest/download/Kothok-portable.zip`;

const features = [
  { icon: "🔒", title: "১০০% অফলাইন", text: "ইন্টারনেট, ক্লাউড বা API কিছুই লাগে না। আপনার ভয়েস কখনো পিসির বাইরে যায় না।" },
  { icon: "🇧🇩", title: "বাংলা + English একসাথে", text: "\"আমি আজকে I want to make a coffee\" — যেভাবে কথা বলেন, সেভাবেই লেখা।" },
  { icon: "⌨️", title: "যেকোনো অ্যাপে", text: "Word, Chrome, Facebook, WhatsApp, VS Code — কার্সর যেখানে, লেখা সেখানে।" },
  { icon: "⌨️", title: "Avro-র মতো বাংলা টাইপিং", text: "F12 চাপুন, ইংরেজি অক্ষরে লিখুন: ami → আমি, somossa → সমস্যা। ডিকশনারি থেকে শব্দ সাজেশন, ↑ ↓ দিয়ে বাছাই — ভয়েস আর টাইপিং এক অ্যাপেই।" },
  { icon: "🧭", title: "Avro-র মতো floating bar", text: "ছোট একটা bar-এ বাংলা / EN আর মাইক। right-click করলেই সব অপশন — কী বদলানো, জায়গা বদলানো, tray-তে minimize। টেনে taskbar-এ ফেললেও লুকিয়ে যায়।" },
  { icon: "🎯", title: "Hotwords আর Text shortcuts", text: "নিজের নাম বা বিশেষ শব্দ ঠিক বানানে আসে; ;addr লিখে Space চাপলেই পুরো ঠিকানা বসে যায়।" },
  { icon: "🎧", title: "অডিও ফাইল থেকে লেখা", text: "WhatsApp ভয়েস মেসেজ, mp3, wav — ফাইল দিন, কথক লিখে দেবে। Copy বা .txt সেভ।" },
  { icon: "📦", title: "ইনস্টলার বা portable", text: "Kothok-Setup.exe দিয়ে সাধারণ অ্যাপের মতো ইনস্টল করুন (admin লাগে না), অথবা portable zip খুলে সরাসরি চালান।" },
  { icon: "🎚️", title: "লাইভ popup, যেখানে চান", text: "কথা বলার সময় সাউন্ড বার নড়ে। popup-টা নিচে মাঝখানে, ঘড়ির উপরে, বাম কোণে বা উপরে — যেখানে খুশি রাখুন।" },
  { icon: "📝", title: "নিজের শব্দ তালিকা", text: "নাম বা যে শব্দ বারবার ভুল আসে, \"Word fixes\"-এ একবার লিখে দিন (ভুল = সঠিক) — এরপর থেকে নিজে থেকেই ঠিক হয়ে যাবে।" },
  { icon: "❗", title: "মুখে বলে যতিচিহ্ন", text: "\"দাঁড়ি\", \"কমা\", \"প্রশ্নবোধক\", \"নতুন লাইন\" বলুন — চিহ্ন নিজে বসে যাবে। English-এ \"comma\", \"full stop\"-ও চলে।" },
  { icon: "🕘", title: "History ও শব্দের হিসাব", text: "সব লেখা সেভ থাকে, খুঁজে এক ক্লিকে কপি করুন। আজ আর মোট কত শব্দ বললেন তাও দেখা যায়। Esc চাপলে বাতিল।" },
  { icon: "⚡", title: "সবসময় রেডি", text: "পিসি চালু, sleep থেকে ফেরা বা লক খোলার পরেও শর্টকাট সাথে সাথে কাজ করে; মাইক বদলালেও নিজে খুঁজে নেয়।" },
  { icon: "🌗", title: "লাইট / ডার্ক থিম", text: "লাইট, ডার্ক, অথবা Windows-এর থিমের সাথে মিলিয়ে — যেটা চোখে আরাম।" },
  { icon: "🔄", title: "নিজে থেকে আপডেট", text: "নতুন ভার্সন এলে ব্যাকগ্রাউন্ডে চুপচাপ আপডেট হয়ে যায়, আপনার সেটিংস ঠিক থাকে।" },
  { icon: "🧠", title: "আপনার শব্দ শিখে নেয়", text: "যে শব্দ বেশি লেখেন বা বলেন, বাংলা টাইপিংয়ের সাজেশনে সেটাই আগে আসে। Avro চালু থাকলে কথক নিজে সরে দাঁড়ায় — F12 Avro-ই পায়।" },
  { icon: "💚", title: "ফ্রি ও ওপেন সোর্স", text: "MIT লাইসেন্স। কোড GitHub-এ খোলা — দেখুন, শিখুন, অবদান রাখুন।" },
];

// what came in the latest version - screenshots are from the real app
const whatsNew = [
  {
    tag: "নতুন Installer",
    title: "Next চাপলেই ইনস্টল, আপডেট নিজে থেকেই",
    text: "Kothok-Setup.exe চালান — admin লাগে না, Start menu আর Desktop-এ আইকন বসে যায়। নতুন ভার্সন এলে Windows নোটিফিকেশন আসে, tray মেনুর \"Update now\" চাপলেই আপডেট — নাহলে আপনি ফাঁকা থাকলে নিজে থেকেই হয়ে যায়। আপনার সেটিংস, শব্দ তালিকা সব ঠিক থাকে।",
    img: "/features/installer.png", w: 598, h: 464, alt: "কথক installer-এর welcome page",
  },
  {
    tag: "Avro-র মতো",
    title: "নতুন floating bar, right-click করলেই সব",
    text: "ছোট্ট bar-এ শুধু বাংলা / EN আর মাইক। right-click করলে আধুনিক মেনু: বাংলা টাইপিং আর সাজেশনের সুইচ, কোন কী দিয়ে চালু হবে, bar কোথায় থাকবে, সেটিংস আর Minimize to tray। টেনে যেকোনো জায়গায় রাখুন, taskbar-এ ফেলে দিলে tray-তে চলে যায়।",
    img: "/features/bar-menu.png", bare: true, w: 303, h: 526, alt: "কথক-এর floating bar আর right-click মেনু",
  },
  {
    tag: "Hotwords + Text shortcuts",
    title: "আপনার নিজের শব্দ, আপনার নিজের শর্টকাট",
    text: "নিজের নাম, কোম্পানি বা বিশেষ শব্দ Hotwords-এ লিখে রাখুন — কথা বলার সময় এগুলো বেশি গুরুত্ব পায়, কাছাকাছি শোনালেও ঠিক বানানে বসে। আর ;addr লিখে Space চাপলেই পুরো ঠিকানা, ;mail দিলে ইমেইল — যেকোনো অ্যাপে, বাংলা বা English মোডে।",
    img: "/features/my-words.png", w: 562, h: 552, alt: "My words: Hotwords, Text shortcuts আর Word fixes",
  },
  {
    tag: "অডিও ফাইল → লেখা",
    title: "ভয়েস মেসেজ বা রেকর্ডিং থেকে লেখা",
    text: "WhatsApp ভয়েস মেসেজ (.opus), mp3, wav বা flac ফাইল বেছে দিন — কথক পুরোটা শুনে লিখে দেবে, অফলাইনেই। লম্বা রেকর্ডিং টুকরো টুকরো করে লেখে, কতটা হলো তা দেখায়; শেষে Copy বা .txt হিসেবে সেভ।",
    img: "/features/file-text.png", w: 642, h: 532, alt: "Audio file → text উইন্ডো",
  },
];

const steps = [
  { n: "১", title: "ডাউনলোড করে ইনস্টল করুন", text: "Kothok-Setup.exe চালান — Next চাপলেই হবে, admin লাগে না" },
  { n: "২", title: "Kothok.exe চালান", text: "অ্যাপটা ঘড়ির পাশে system tray-তে বসে থাকবে" },
  { n: "৩", title: "Alt+R চেপে ধরে কথা বলুন", text: "ছেড়ে দিলেই লেখা বসে যাবে। টাইপ করতে চাইলে F12 — Avro-র মতো বাংলা" },
];

const faqs = [
  { q: "সত্যিই কি ইন্টারনেট লাগে না?", a: "না। ভয়েস চেনার মডেল আপনার পিসিতেই চলে। শুধু নতুন ভার্সন আছে কিনা দেখতে অ্যাপ GitHub-এ একবার চেক করে, আর সেটাও tray মেনু থেকে বন্ধ করা যায়।" },
  { q: "Windows \"protected your PC\" দেখাচ্ছে, কী করব?", a: "exe-টা code-signed না বলে SmartScreen এই সতর্কবার্তা দেখায়। More info → Run anyway চাপুন। পুরো সোর্স কোড GitHub-এ আছে।" },
  { q: "English শব্দ বাংলা অক্ষরে আসছে কেন?", a: "বাক্যের মাঝখানে English বললে, English অংশের আগে-পরে একটু থামুন। তাহলে সেটা English অক্ষরে লেখা হবে।" },
  { q: "শর্টকাট বদলানো যায়?", a: "হ্যাঁ। সেটিংসে Change shortcut চেপে নিজের পছন্দের কী-কম্বিনেশন দিন। চেপে ধরে বলা বা একবার চেপে শুরু/শেষ — দুই মোডই আছে।" },
  { q: "কোন পিসিতে চলবে?", a: "Windows 10/11 (64-bit), ৪ GB+ RAM আর একটা মাইক্রোফোন। প্রায় ৪০০ MB জায়গা লাগে।" },
];

export default function Home() {
  return (
    <>
      <header className="nav">
        <div className="wrap nav-inner">
          <a href="#" className="brand">
            <img src="/logo.png" alt="" width="34" height="34" />
            <span className="bn">কথক</span>
            <span className="en">Kothok</span>
          </a>
          <div className="nav-right">
          <nav>
            <a href="#new">নতুন</a>
            <a href="#features">বৈশিষ্ট্য</a>
            <a href="#how">ব্যবহার</a>
            <a href="#faq">প্রশ্নোত্তর</a>
            <a href={REPO} className="gh">GitHub</a>
          </nav>
          <ThemeSwitch />
          </div>
        </div>
      </header>

      <main>
        <section className="hero">
          <div className="wrap hero-grid">
            <div>
              <p className="pill">Windows 10 / 11 · ফ্রি · ওপেন সোর্স</p>
              {/* was: বলুন, <span className="accent">লেখা হয়ে যাক</span> (voice only; app now also types) */}
              <h1>
                বলুন <span className="accent">বা লিখুন</span>
              </h1>
              {/* was: কথক একটা অফলাইন বাংলা + English ভয়েস টাইপিং অ্যাপ। যেকোনো অ্যাপে শর্টকাট চেপে কথা বলুন — লেখা ঠিক
                কার্সরের জায়গায় বসে যাবে। কোনো ইন্টারনেট বা অ্যাকাউন্ট লাগে না। */}
              <p className="lead">
                অফলাইন বাংলা ভয়েস টাইপিং আর Avro-র মতো কীবোর্ড — এক অ্যাপে। Alt+R চেপে বলুন, F12 চেপে লিখুন।
              </p>
              <div className="cta">
                <a className="btn primary" href={DOWNLOAD}>
                  ⬇ ফ্রি ডাউনলোড (Installer)
                </a>
                <a className="btn ghost" href={PORTABLE}>
                  Portable zip
                </a>
                <a className="btn ghost" href={REPO}>
                  সোর্স কোড দেখুন
                </a>
              </div>
              <ReleaseInfo />
            </div>
            <Demo />
          </div>
        </section>

        <section id="new" className="section alt">
          <div className="wrap">
            <p className="pill center-pill">নতুন ভার্সনে যা এসেছে</p>
            <h2>আরও সহজ, আরও আপনার মতো</h2>
            <div className="news">
              {whatsNew.map((f, i) => (
                <article className={"new-row" + (i % 2 ? " flip" : "")} key={f.title}>
                  <div className="new-text">
                    <span className="new-tag">{f.tag}</span>
                    <h3>{f.title}</h3>
                    <p>{f.text}</p>
                  </div>
                  <div className="stage">
                    <img className={f.bare ? "bare" : undefined} src={f.img} alt={f.alt} width={f.w} height={f.h} loading="lazy" />
                  </div>
                </article>
              ))}
            </div>
          </div>
        </section>

        <section id="features" className="section">
          <div className="wrap">
            <h2>কেন কথক?</h2>
            <div className="grid3">
              {features.map((f) => (
                <div className="card" key={f.title}>
                  <div className="icon">{f.icon}</div>
                  <h3>{f.title}</h3>
                  <p>{f.text}</p>
                </div>
              ))}
            </div>
          </div>
        </section>

        <section id="how" className="section alt">
          <div className="wrap how-grid">
            <div>
              <h2>তিন ধাপে শুরু</h2>
              <ol className="steps">
                {steps.map((s) => (
                  <li key={s.n}>
                    <span className="num">{s.n}</span>
                    <div>
                      <h3>{s.title}</h3>
                      <p>{s.text}</p>
                    </div>
                  </li>
                ))}
              </ol>
              <p className="muted small">
                সেটিংস থেকে শর্টকাট, মোড, মাইক্রোফোন, ইঞ্জিন (বাংলা + English / শুধু বাংলা) থিম (লাইট / ডার্ক / ডিভাইস) আর popup-এর জায়গা সব বদলানো যায়।
              </p>
            </div>
            <figure className="shot">
              <img className="only-light" src="/screenshot-light.png" alt="Kothok-এর সেটিংস উইন্ডো" width="900" height="900" />
              <img className="only-dark" src="/screenshot-dark.png" alt="Kothok-এর সেটিংস উইন্ডো (ডার্ক থিম)" width="900" height="900" />
              <figcaption>কথক-এর সেটিংস উইন্ডো</figcaption>
            </figure>
          </div>
        </section>

        <section className="section">
          <div className="wrap tray">
            <h2>Tray আইকন দেখে বুঝুন অ্যাপ কী করছে</h2>
            <div className="states">
              <div><img src="/states/idle.png" alt="" width="64" height="64" /><span>প্রস্তুত</span></div>
              <div><img src="/states/rec.png" alt="" width="64" height="64" /><span>শুনছে</span></div>
              <div><img src="/states/busy.png" alt="" width="64" height="64" /><span>লিখছে</span></div>
              <div><img src="/states/error.png" alt="" width="64" height="64" /><span>সমস্যা</span></div>
            </div>
          </div>
        </section>

        <section id="faq" className="section alt">
          <div className="wrap narrow">
            <h2>প্রশ্নোত্তর</h2>
            {faqs.map((f) => (
              <details key={f.q}>
                <summary>{f.q}</summary>
                <p>{f.a}</p>
              </details>
            ))}
          </div>
        </section>

        <section id="video" className="section">
          <div className="wrap narrow center">
            <h2>দেখুন কীভাবে কাজ করে</h2>
            <div className="video">
              {/* our own promo video (tools/video) - the old YouTube Short embed is kept below, commented */}
              <video src="/kothok-demo.mp4" poster="/kothok-demo-poster.jpg" controls playsInline preload="metadata" />
              {/* <iframe
                src="https://www.youtube-nocookie.com/embed/Hz5dy29OMLA?rel=0"
                title="কথক — ভয়েস টাইপিং ডেমো"
                loading="lazy"
                allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share"
                allowFullScreen
              /> */}
            </div>
            {/* <p className="muted small">
              <a href="https://youtube.com/shorts/Hz5dy29OMLA" className="accent">YouTube-এ দেখুন ↗</a>
            </p> */}
          </div>
        </section>

        <section className="section final">
          <div className="wrap narrow center">
            {/* was: <img src="/logo.png" alt="" width="84" height="84" /> - now the mascot */}
            <img src="/mascot.png" alt="কথক mascot" width="180" height="197" className="mascot" />
            <h2>আজই কথা বলে লেখা শুরু করুন</h2>
            <a className="btn primary" href={DOWNLOAD}>
              ⬇ Kothok ডাউনলোড করুন
            </a>
            <p className="muted small">
              Kothok-Setup.exe · ভয়েস মডেল ও বাংলা ডিকশনারিসহ · প্রায় ১৯০ MB · অথবা{" "}
              <a href={PORTABLE}>portable zip</a>
            </p>
          </div>
        </section>
      </main>

      <footer className="footer">
        <div className="wrap footer-inner">
          <span>© {new Date().getFullYear()} কথক · MIT License</span>
          <span>
            Developed by <a href="https://rotexit.com">rotexit.com</a> · <a href={REPO}>GitHub</a>
          </span>
        </div>
      </footer>
    </>
  );
}
