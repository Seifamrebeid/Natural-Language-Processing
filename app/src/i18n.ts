// The applicant chat in English or Arabic. The choice sets the chat's text and
// direction and the language the microphone listens for. Answers come back in the
// language of the question (the server detects it), whatever the interface shows.
// The staff page and the detail tabs (sources, evaluation, trace) stay English.

import { createContext, useContext } from "react";
import type { WorkflowStatus } from "./types";

export type Lang = "en" | "ar";

const STORAGE_KEY = "chat-language";

export function savedLang(): Lang {
  try {
    const saved = localStorage.getItem(STORAGE_KEY);
    if (saved === "en" || saved === "ar") return saved;
  } catch {
    // Storage can be blocked; fall back to the browser's language.
  }
  return navigator.language?.toLowerCase().startsWith("ar") ? "ar" : "en";
}

export function saveLang(lang: Lang) {
  try {
    localStorage.setItem(STORAGE_KEY, lang);
  } catch {
    // The choice still applies to this visit.
  }
}

// BCP 47 tags for speech recognition and the speaking voice. Egyptian Arabic is
// what most applicants speak; the browser also understands Modern Standard Arabic with it.
export const SPEECH_LANG: Record<Lang, string> = { en: "en-US", ar: "ar-EG" };

interface Strings {
  title: string;
  subtitle: string;
  notOfficial: string;
  welcomeTitle: string;
  welcomeText: string;
  loadingHistory: string;
  placeholder: string;
  replyPlaceholder: string;
  listeningPlaceholder: string;
  askLabel: string;
  replyLabel: string;
  send: string;
  replyingToStaff: string;
  replyToStaff: string;
  cancel: string;
  model: string;
  note: string;
  assistant: string;
  expiredBadge: string;
  expiredText: string;
  passedToStaff: (reason: string) => string;
  staffAsks: string;
  reply: string;
  staffAskedToast: string;
  staffRepliedToast: string;
  historyError: (message: string) => string;
  // Progress while the answer is worked out, by the step that has just finished
  // ("classify:<route>" after classification, since the route decides what comes next).
  working: string;
  progress: Record<string, string>;
  // Voice
  mic: string;
  micStop: string;
  voiceChat: string;
  voiceChatOn: string;
  voiceChatHint: string;
  listeningDictate: string;
  listeningVoiceChat: string;
  finishingSpeech: string;
  speaking: string;
  stopSpeaking: string;
  readAloud: string;
  voiceUnavailable: string;
  noMicrophone: string;
  transcribeFailed: (detail: string) => string;
  micDenied: string;
  noVoice: string;
  heardNothing: string;
  interfaceLanguage: string;
  status: Record<WorkflowStatus, string>;
  routes: Record<string, string>;
  reasons: Record<string, string>;
  suggestions: { tag: string; text: string }[];
}

const en: Strings = {
  title: "Admissions Assistant",
  subtitle: "AASTMT admissions questions · student project",
  notOfficial: "Not an official AASTMT service",
  welcomeTitle: "Ask about AASTMT admissions",
  welcomeText:
    "Programs, tuition fees, fee categories, discounts, payment, requirements and transfers. Every answer shows its sources and how it was checked. Type, or press the microphone and speak, in English or Arabic.",
  loadingHistory: "Loading your saved chat…",
  placeholder: "Ask a complete question, e.g. How much is Law per semester?",
  replyPlaceholder: "Type your reply to staff…",
  listeningPlaceholder: "Listening… speak now",
  askLabel: "Your admissions question",
  replyLabel: "Your reply to staff",
  send: "Send",
  replyingToStaff: "Replying to staff:",
  replyToStaff: "Reply to staff",
  cancel: "Cancel",
  model: "Model",
  note: "Answers can be wrong. Confirm with AASTMT: 19838 · www.aast.edu. Ask one complete question at a time.",
  assistant: "Assistant",
  expiredBadge: "Expired",
  expiredText:
    "This question was waiting for staff when the server restarted, so the review was lost. Please ask it again or call AASTMT on 19838.",
  passedToStaff: (reason) =>
    `I passed your question to a staff member (${reason.toLowerCase()}). Their reply will appear here. You can also call AASTMT on 19838.`,
  staffAsks: "A staff member asks:",
  reply: "Reply",
  staffAskedToast: "Staff asked you a question.",
  staffRepliedToast: "Staff replied to your question.",
  historyError: (message) => `Could not load your saved chat: ${message}`,
  working: "Working on it…",
  progress: {
    start: "Checking your question…",
    validate_input: "Understanding your question…",
    "classify:retrieve": "Searching the documents…",
    "classify:converse": "Replying…",
    "classify:human_review": "Passing it to staff…",
    "classify:out_of_scope": "Almost done…",
    retrieve: "Writing the answer…",
    generate: "Checking the answer against the sources…",
    evaluate: "Improving the search…",
    refine_query: "Searching again…",
    converse: "Almost done…",
    human_review: "Passing it to staff…",
    finalize: "Almost done…",
  },
  mic: "Speak: your words are typed into the box",
  micStop: "Finish speaking",
  voiceChat: "Voice chat",
  voiceChatOn: "Voice chat on",
  voiceChatHint: "Hands-free: each question is sent when you pause, the answer is read aloud, then the microphone opens again",
  listeningDictate: "Listening… your words appear above. Pause or press the microphone to finish, then send.",
  listeningVoiceChat: "Listening… pause when you have finished your question and it is sent.",
  finishingSpeech: "Writing down what you said…",
  speaking: "Speaking…",
  stopSpeaking: "Stop",
  readAloud: "Read aloud",
  voiceUnavailable: "Voice input is not installed on the server (README: Voice setup). Please type your question.",
  noMicrophone: "No microphone was found. Connect one, or type your question.",
  transcribeFailed: (detail) => `Could not turn your speech into text. ${detail}`,
  micDenied: "The microphone is blocked. Allow it in the browser's site settings (the icon left of the address) to speak your questions.",
  noVoice: "No voice for this language is available, so the answer is shown but not read aloud.",
  heardNothing: "I did not hear a question. Press the microphone and try again.",
  interfaceLanguage: "Language",
  status: {
    running: "Working",
    answered: "Answered",
    awaiting_review: "Waiting for staff",
    awaiting_applicant: "Staff asked a question",
    resolved_by_reviewer: "Answered by staff",
    declined: "Referred to admissions",
    invalid_input: "Not accepted",
    error: "Error",
  },
  routes: {
    retrieve: "Knowledge-base search",
    converse: "Conversation",
    out_of_scope: "Out of scope",
    human_review: "Human review",
  },
  reasons: {
    complaint: "Complaint",
    exception_request: "Exception request",
    individual_eligibility: "Individual eligibility",
    staff_referral: "Staff case",
    insufficient_evidence: "Not enough evidence",
    needs_confirmation: "Source needs confirmation",
  },
  // Demo questions, one per branch of the graph, plus one whose first search fails and is retried.
  suggestions: [
    { tag: "Fee", text: "What is the application fee?" },
    { tag: "Multi-step", text: "I got 75% in Thanaweya Amma. How much is Engineering per semester?" },
    { tag: "Self-correction", text: "Can I get my money back?" },
    { tag: "Conversation", text: "Hello, what can you help me with?" },
    { tag: "Out of scope", text: "What is the weather in Cairo today?" },
    { tag: "Staff review", text: "I missed the payment deadline. Can you make an exception for me?" },
  ],
};

const ar: Strings = {
  title: "مساعد القبول",
  subtitle: "أسئلة القبول بالأكاديمية العربية · مشروع طلابي",
  notOfficial: "ليست خدمة رسمية من الأكاديمية",
  welcomeTitle: "اسأل عن القبول في الأكاديمية",
  welcomeText:
    "البرامج والمصروفات الدراسية وفئات المصروفات والخصومات والدفع والشروط والتحويل. كل إجابة تعرض مصادرها وكيف تم التحقق منها. اكتب سؤالك، أو اضغط على الميكروفون وتحدث بالعربية أو الإنجليزية.",
  loadingHistory: "جارٍ تحميل محادثتك المحفوظة…",
  placeholder: "اكتب سؤالًا كاملًا، مثل: كم مصروفات كلية الحقوق في الفصل الدراسي؟",
  replyPlaceholder: "اكتب ردك على الموظف…",
  listeningPlaceholder: "أستمع إليك… تحدث الآن",
  askLabel: "سؤالك عن القبول",
  replyLabel: "ردك على الموظف",
  send: "إرسال",
  replyingToStaff: "الرد على الموظف:",
  replyToStaff: "رد على الموظف",
  cancel: "إلغاء",
  model: "النموذج",
  note: "قد تكون الإجابات غير دقيقة. تأكد من الأكاديمية: 19838 · www.aast.edu. اسأل سؤالًا كاملًا واحدًا في كل مرة.",
  assistant: "المساعد",
  expiredBadge: "منتهي",
  expiredText:
    "كان هذا السؤال في انتظار أحد الموظفين عندما أُعيد تشغيل الخادم، فضاعت المراجعة. يرجى طرحه مرة أخرى أو الاتصال بالأكاديمية على 19838.",
  passedToStaff: (reason) =>
    `أرسلت سؤالك إلى أحد موظفي القبول (${reason}). سيظهر رده هنا. يمكنك أيضًا الاتصال بالأكاديمية على 19838.`,
  staffAsks: "يسأل أحد الموظفين:",
  reply: "رد",
  staffAskedToast: "أرسل لك أحد الموظفين سؤالًا.",
  staffRepliedToast: "رد أحد الموظفين على سؤالك.",
  historyError: (message) => `تعذر تحميل محادثتك المحفوظة: ${message}`,
  working: "جارٍ العمل…",
  progress: {
    start: "أتحقق من سؤالك…",
    validate_input: "أفهم سؤالك…",
    "classify:retrieve": "أبحث في المستندات…",
    "classify:converse": "أكتب الرد…",
    "classify:human_review": "أحوّل السؤال إلى الموظفين…",
    "classify:out_of_scope": "لحظات…",
    retrieve: "أكتب الإجابة…",
    generate: "أراجع الإجابة مع المصادر…",
    evaluate: "أحسّن البحث…",
    refine_query: "أبحث مرة أخرى…",
    converse: "لحظات…",
    human_review: "أحوّل السؤال إلى الموظفين…",
    finalize: "لحظات…",
  },
  mic: "تحدث: يُكتب كلامك في المربع",
  micStop: "إنهاء التحدث",
  voiceChat: "محادثة صوتية",
  voiceChatOn: "المحادثة الصوتية تعمل",
  voiceChatHint: "دون استخدام اليدين: يُرسل سؤالك عندما تتوقف عن الكلام، وتُقرأ الإجابة، ثم يفتح الميكروفون من جديد",
  listeningDictate: "أستمع… يظهر كلامك في المربع. توقف أو اضغط على الميكروفون للإنهاء، ثم أرسل.",
  listeningVoiceChat: "أستمع… توقف عن الكلام عند انتهاء سؤالك وسيُرسل.",
  finishingSpeech: "أكتب ما قلته…",
  speaking: "أتحدث…",
  stopSpeaking: "إيقاف",
  readAloud: "اقرأ بصوت عالٍ",
  voiceUnavailable: "الإدخال الصوتي غير مثبت على الخادم (README: Voice setup). يرجى كتابة سؤالك.",
  noMicrophone: "لم يتم العثور على ميكروفون. قم بتوصيل ميكروفون أو اكتب سؤالك.",
  transcribeFailed: (detail) => `تعذر تحويل كلامك إلى نص. ${detail}`,
  micDenied: "الميكروفون محظور. اسمح به من إعدادات الموقع في المتصفح (الرمز بجوار العنوان) لتتحدث بأسئلتك.",
  noVoice: "لا يتوفر صوت لهذه اللغة، لذلك تظهر الإجابة دون قراءتها.",
  heardNothing: "لم أسمع شيئًا. اضغط على الميكروفون وحاول مرة أخرى.",
  interfaceLanguage: "اللغة",
  status: {
    running: "جارٍ العمل",
    answered: "تمت الإجابة",
    awaiting_review: "في انتظار الموظفين",
    awaiting_applicant: "سؤال من الموظفين",
    resolved_by_reviewer: "أجاب أحد الموظفين",
    declined: "أُحيل إلى القبول",
    invalid_input: "غير مقبول",
    error: "خطأ",
  },
  routes: {
    retrieve: "بحث في المستندات",
    converse: "محادثة",
    out_of_scope: "خارج النطاق",
    human_review: "مراجعة بشرية",
  },
  reasons: {
    complaint: "شكوى",
    exception_request: "طلب استثناء",
    individual_eligibility: "حالة فردية",
    staff_referral: "حالة للموظفين",
    insufficient_evidence: "لا توجد معلومات كافية",
    needs_confirmation: "المصدر يحتاج إلى تأكيد",
  },
  suggestions: [
    { tag: "رسوم", text: "كم رسوم التقديم؟" },
    { tag: "عدة خطوات", text: "حصلت على 75% في الثانوية العامة. كم مصروفات الهندسة في الفصل الدراسي؟" },
    { tag: "تصحيح ذاتي", text: "هل يمكنني استرداد أموالي؟" },
    { tag: "محادثة", text: "مرحبًا، بماذا يمكنك مساعدتي؟" },
    { tag: "خارج النطاق", text: "ما حالة الطقس في القاهرة اليوم؟" },
    { tag: "مراجعة الموظفين", text: "فاتني موعد الدفع. هل يمكن عمل استثناء لي؟" },
  ],
};

export const STRINGS: Record<Lang, Strings> = { en, ar };

export const LangContext = createContext<Lang>("en");

export const useStrings = () => STRINGS[useContext(LangContext)];

export const tr = (labels: Record<string, string>, value: string | null) =>
  value ? (labels[value] ?? value.replaceAll("_", " ")) : "—";
