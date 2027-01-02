"""Key-free voice controls for the Streamlit app, built on the browser's own Web Speech API.

- Speech to text: SpeechRecognition (Chrome and Edge; Edge/Chrome send the audio to their
  vendor's speech service, so an internet connection is needed). English (India) and Hindi.
- Text to speech: speechSynthesis (uses voices installed in the OS/browser; works offline
  for local voices). A Hindi voice must exist on the device.
- Works on http://localhost or https:// pages only (browser rule for microphone access).

The recognised text is placed in the chat box and sent after a moment, so that someone who reads little
does not have to check it or find a button.
"""
from __future__ import annotations

import json
import re

import streamlit.components.v1 as components

_TEMPLATE = r"""
<style>
  body { margin:0; font-family: "Source Sans", system-ui, sans-serif; color:#18221c; }
  .bar { display:flex; flex-wrap:wrap; gap:8px; align-items:stretch; }
  #mic { flex:2 1 150px; min-height:52px; font-size:1rem; padding:6px 10px; border-radius:12px; display:flex; align-items:center; justify-content:center; gap:10px; }
  #say, #stop { flex:1 1 70px; font-size:.9rem; border-radius:10px; min-height:52px; padding:6px 10px; }
  #mic svg { width:22px; height:22px; fill:currentColor; }
  button { font:inherit; font-weight:600; min-height:46px; padding:8px 18px; border-radius:999px; border:1.5px solid #153f36;
           background:#fff; color:#18221c; cursor:pointer; }
  button.primary { background:#153f36; color:#fff; }
  button[aria-pressed="true"] { background:#b3261e; border-color:#b3261e; color:#fff; }
  button:disabled { opacity:.5; cursor:not-allowed; }
  button:focus-visible { outline:3px solid #0b3d91; outline-offset:2px; }
  #status { margin-top:8px; min-height:1.4em; font-size:.95rem; }
  #status.err { color:#9c1c14; } #status.ok { color:#153f36; }
  #heard { margin-top:6px; font-size:.95rem; background:#fff; border:1px dashed #153f36; padding:6px 10px;
           border-radius:8px; display:none; }
  @media (prefers-reduced-motion: no-preference) { button { transition: background .15s; } }
</style>
<div class="bar" role="group" aria-label="__GROUP__">
  <button id="mic" class="primary" type="button" aria-pressed="false"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 14a3 3 0 0 0 3-3V5a3 3 0 0 0-6 0v6a3 3 0 0 0 3 3zm5-3a5 5 0 0 1-10 0H5a7 7 0 0 0 6 6.9V21h2v-3.1A7 7 0 0 0 19 11h-2z"/></svg><span>__SPEAK__</span></button>
  <button id="say" type="button">__READ__</button>
  <button id="stop" type="button">__STOP__</button>
</div>
<div id="status" role="status" aria-live="polite"></div>
<div id="heard" aria-live="polite"></div>
<script>
(function () {
  const LANG = "__LANG__";            // e.g. hi-IN or en-IN
  const SHORT = LANG.slice(0, 2);
  const ANSWER = __ANSWER__;
  const MSG = __MESSAGES__;
  const $ = (id) => document.getElementById(id);
  const status = $("status"), heard = $("heard"), mic = $("mic"), say = $("say"), stop = $("stop");
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  const synth = window.speechSynthesis;
  let rec = null, listening = false;

  function show(text, kind) { status.textContent = text; status.className = kind || ""; }

  function fillChat(text) {
    try {
      const doc = window.parent.document;
      const box = doc.querySelector('textarea[data-testid="stChatInputTextArea"]') ||
                  doc.querySelector('[data-testid="stChatInput"] textarea');
      if (!box) return false;
      const setter = Object.getOwnPropertyDescriptor(window.parent.HTMLTextAreaElement.prototype, "value").set;
      setter.call(box, text);
      box.dispatchEvent(new window.parent.Event("input", { bubbles: true }));
      box.focus();
      // send by itself: someone who reads little should not have to check text and find a button
      setTimeout(() => {
        const send = doc.querySelector('[data-testid="stChatInputSubmitButton"]');
        if (send) send.click();
      }, 900);
      return true;
    } catch (e) { return false; }
  }

  // ---------- speech to text ----------
  if (!SR) {
    mic.disabled = true;
    show(MSG.noStt, "err");
  } else {
    mic.addEventListener("click", () => {
      if (listening) { rec && rec.stop(); return; }
      rec = new SR();
      rec.lang = LANG; rec.interimResults = true; rec.continuous = false; rec.maxAlternatives = 1;
      let finalText = "";
      rec.onstart = () => { listening = true; mic.setAttribute("aria-pressed", "true"); mic.querySelector("span").textContent = MSG.listening; show(MSG.speakNow, "ok"); heard.style.display = "none"; };
      rec.onresult = (ev) => {
        let interim = "";
        for (let i = ev.resultIndex; i < ev.results.length; i++) {
          const piece = ev.results[i][0].transcript;
          if (ev.results[i].isFinal) finalText += piece; else interim += piece;
        }
        heard.style.display = "block"; heard.textContent = (finalText + interim).trim();
      };
      rec.onerror = (ev) => {
        const map = { "not-allowed": MSG.denied, "service-not-allowed": MSG.denied, "no-speech": MSG.noSpeech,
                      "audio-capture": MSG.noMic, "network": MSG.network, "language-not-supported": MSG.langNo };
        show(map[ev.error] || (MSG.genericErr + " (" + ev.error + ")"), "err");
      };
      rec.onend = () => {
        listening = false; mic.setAttribute("aria-pressed", "false"); mic.querySelector("span").textContent = MSG.speak;
        const text = finalText.trim();
        if (text) {
          if (fillChat(text)) show(MSG.filled, "ok");
          else show(MSG.copyManually, "err");
        } else if (!status.classList.contains("err")) { show(MSG.noSpeech, "err"); }
      };
      try { rec.start(); } catch (e) { show(MSG.genericErr, "err"); }
    });
  }

  // ---------- text to speech ----------
  function pickVoice() {
    const voices = synth ? synth.getVoices() : [];
    const exact = voices.filter(v => v.lang.replace("_", "-").toLowerCase() === LANG.toLowerCase());
    const same = voices.filter(v => v.lang.toLowerCase().startsWith(SHORT));
    return (exact[0] || same[0] || null);
  }
  function chunks(text) {
    const parts = text.replace(/\s+/g, " ").match(/[^.!?।]+[.!?।]*/g) || [text];
    const out = []; let cur = "";
    for (const p of parts) { if ((cur + p).length > 180 && cur) { out.push(cur); cur = p; } else cur += p; }
    if (cur.trim()) out.push(cur);
    return out;
  }
  if (!synth) {
    say.disabled = true; stop.disabled = true; show(MSG.noTts, "err");
  } else {
    say.addEventListener("click", () => {
      if (!ANSWER) { show(MSG.nothingToRead, "err"); return; }
      const voice = pickVoice();
      if (!voice) { show(MSG.noVoice, "err"); return; }
      synth.cancel();
      chunks(ANSWER).forEach((piece) => {
        const u = new SpeechSynthesisUtterance(piece);
        u.voice = voice; u.lang = voice.lang; u.rate = 0.95;
        u.onerror = () => show(MSG.genericErr, "err");
        synth.speak(u);
      });
      show(MSG.reading + " (" + voice.name + ")", "ok");
    });
    stop.addEventListener("click", () => { synth.cancel(); rec && listening && rec.stop(); show(""); });
    if (synth.onvoiceschanged !== undefined) synth.onvoiceschanged = () => {};
  }
  window.addEventListener("pagehide", () => { synth && synth.cancel(); });
})();
</script>
"""

_MESSAGES = {
    "en": {
        "group": "Voice controls",
        "speak": "Speak",
        "read": "Listen",
        "stop": "Stop",
        "listening": "Stop listening",
        "speakNow": "Listening... speak now.",
        "filled": "Got it. Looking for your answer...",
        "copyManually": "Heard you, but could not fill the chat box. Please type your question instead.",
        "noStt": "This browser cannot turn speech into text. Use Chrome or Edge, or type your question.",
        "denied": "Microphone is blocked. Click the lock icon next to the web address, allow the microphone, and reload.",
        "noSpeech": "I did not hear anything. Check your microphone and try again.",
        "noMic": "No microphone was found. Plug one in or pick it in your system sound settings.",
        "network": "Speech recognition needs an internet connection (the browser uses an online service).",
        "langNo": "This browser does not support speech recognition for the chosen language.",
        "genericErr": "Voice did not work this time",
        "noTts": "This browser cannot read text aloud.",
        "nothingToRead": "There is no answer to read yet. Ask a question first.",
        "noVoice": "No English voice is installed on this device. Add one in system speech settings.",
        "reading": "Reading aloud",
    },
    "hi": {
        "group": "आवाज़ नियंत्रण",
        "speak": "बोलें",
        "read": "सुनें",
        "stop": "रोकें",
        "listening": "सुनना रोकें",
        "speakNow": "सुन रहा हूँ... अब बोलें।",
        "filled": "सुन लिया। आपका उत्तर ढूँढ रहे हैं...",
        "copyManually": "आपकी आवाज़ सुनी, पर चैट बॉक्स नहीं भर सका। कृपया प्रश्न टाइप करें।",
        "noStt": "यह ब्राउज़र बोली को लिखित रूप में नहीं बदल सकता। Chrome या Edge उपयोग करें, या टाइप करें।",
        "denied": "माइक्रोफ़ोन बंद है। वेब पते के पास ताले के चिह्न पर क्लिक करके माइक्रोफ़ोन की अनुमति दें और पेज दोबारा खोलें।",
        "noSpeech": "कुछ सुनाई नहीं दिया। माइक्रोफ़ोन जाँचकर फिर कोशिश करें।",
        "noMic": "कोई माइक्रोफ़ोन नहीं मिला।",
        "network": "वाक् पहचान के लिए इंटरनेट ज़रूरी है (ब्राउज़र ऑनलाइन सेवा उपयोग करता है)।",
        "langNo": "चुनी हुई भाषा के लिए यह ब्राउज़र वाक् पहचान समर्थित नहीं करता।",
        "genericErr": "इस बार आवाज़ काम नहीं की",
        "noTts": "यह ब्राउज़र पाठ को बोलकर नहीं पढ़ सकता।",
        "nothingToRead": "अभी सुनाने के लिए कोई उत्तर नहीं है। पहले प्रश्न पूछें।",
        "noVoice": "इस डिवाइस पर हिंदी आवाज़ (voice) इंस्टॉल नहीं है। Windows: Settings > Time & language > Speech > Add voices में हिंदी जोड़ें, या Edge उपयोग करें।",
        "reading": "पढ़ा जा रहा है",
    },
}


def _plain(markdown_text: str) -> str:
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", markdown_text)   # [label](url) -> label
    text = re.sub(r"https?://\S+", "", text)                          # bare links read badly aloud
    text = re.sub(r"\[source:[^\]]+\]", "", text)
    text = re.sub(r"[*_`#>]+", "", text)
    return re.sub(r"\s+", " ", text).strip()


def render_voice_bar(language: str, last_answer: str = "") -> None:
    """Show the voice controls. `language` is "en" or "hi"; `last_answer` is Markdown text."""
    code = "hi" if language == "hi" else "en"
    messages = _MESSAGES[code]
    html = (
        _TEMPLATE.replace("__LANG__", "hi-IN" if code == "hi" else "en-IN")
        .replace("__GROUP__", messages["group"])
        .replace("__SPEAK__", messages["speak"])
        .replace("__READ__", messages["read"])
        .replace("__STOP__", messages["stop"])
        .replace("__MESSAGES__", json.dumps(messages, ensure_ascii=False).replace("</", "<\\/"))
        .replace("__ANSWER__", json.dumps(_plain(last_answer)).replace("</", "<\\/"))  # user text last
    )
    components.html(html, height=96)
