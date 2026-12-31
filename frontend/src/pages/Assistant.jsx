import { useEffect, useRef, useState } from "react";
import { Bot, RotateCcw, Send, Sparkles, User as UserIcon } from "lucide-react";
import BuildSummary from "../components/BuildSummary";
import RichText from "../components/RichText";
import { isStale } from "../components/StaleNotice";
import { ProductCard } from "../components/ProductCard";
import { api } from "../lib/api";
import { useApi } from "../lib/useApi";

const KEY = "partify_chat";
const SUGGESTIONS = [
  "I want a gaming PC for about 1200 JOD, mostly Valorant and Warzone at 1440p",
  "Full gaming setup for 1500 JOD with monitor, mouse and keyboard",
  "Best wireless mouse under 40 JOD",
  "What power supply do I need for an RTX 5070?",
  "بدي جهاز ألعاب بميزانية 1000 دينار",
  "Is a Ryzen 7 7800X3D worth it over a Ryzen 5 7600 for gaming?",
];
const ARABIC = /[؀-ۿ]/;

function load() {
  try {
    return JSON.parse(sessionStorage.getItem(KEY)) || [];
  } catch {
    return [];
  }
}

function Message({ message }) {
  const isUser = message.role === "user";
  const dir = ARABIC.test(message.content) ? "rtl" : "ltr";
  const products = Object.fromEntries((message.products || []).map((p) => [String(p.id), p]));
  return (
    <div className={`flex gap-3 ${isUser ? "flex-row-reverse" : ""}`}>
      <div className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-full ${isUser ? "bg-ink-200 dark:bg-ink-700 text-ink-600 dark:text-ink-300" : "bg-brand-700 text-white"}`}>
        {isUser ? <UserIcon className="h-4 w-4" /> : <Bot className="h-4 w-4" />}
      </div>
      <div className={`min-w-0 max-w-[85%] space-y-3 ${isUser ? "items-end" : ""}`}>
        <div
          dir={dir}
          className={`rounded-2xl px-4 py-3 text-sm ${isUser ? "rounded-tr-sm bg-brand-700 text-white" : "rounded-tl-sm border border-ink-200 dark:border-ink-800 bg-white dark:bg-ink-900 text-ink-800 dark:text-ink-100 shadow-sm"}`}
        >
          {isUser ? <p className="whitespace-pre-wrap">{message.content}</p> : <RichText text={message.content} products={products} />}
        </div>
        {message.build && <BuildSummary build={message.build} />}
        {!message.build && message.products?.length > 0 && (
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
            {message.products.slice(0, 6).map((p) => <ProductCard key={p.id} product={p} />)}
          </div>
        )}
      </div>
    </div>
  );
}

export default function Assistant() {
  const [messages, setMessages] = useState(load);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const bottom = useRef(null);
  const latest = useRef(null);
  const { data: meta } = useApi("/meta");
  const { data: stores } = useApi("/stores");

  useEffect(() => {
    try {
      sessionStorage.setItem(KEY, JSON.stringify(messages.slice(-30)));
    } catch {
      /* ignore */
    }
    if (!messages.length) return;
    // A long answer (text + product cards) is shown from its first line, not from its end.
    const answered = !busy && messages.at(-1)?.role === "assistant";
    if (answered) latest.current?.scrollIntoView({ behavior: "smooth", block: "start" });
    else bottom.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages, busy]);

  const send = async (text) => {
    const content = text.trim();
    if (!content || busy) return;
    const next = [...messages, { role: "user", content }];
    setMessages(next);
    setInput("");
    setBusy(true);
    setError(null);
    try {
      const res = await api("/chat", {
        method: "POST",
        body: { messages: next.map(({ role, content: c }) => ({ role, content: c })) },
      });
      setMessages([...next, { role: "assistant", content: res.reply, products: res.products, build: res.build, mode: res.mode }]);
    } catch (err) {
      setError(err.message);
      setMessages(next);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="mx-auto flex h-[calc(100dvh-4rem-1px)] max-w-4xl flex-col px-4">
      <div className="flex items-center justify-between border-b border-ink-200 dark:border-ink-800 py-4">
        <div className="flex items-center gap-3">
          <div className="rounded-lg bg-brand-700 p-2 text-white"><Bot className="h-5 w-5" /></div>
          <div>
            <h1 className="text-lg font-bold">PC build assistant</h1>
            <p className="text-xs text-ink-500 dark:text-ink-400">
              {meta?.chat_ai_enabled ? "Powered by Claude. " : "Offline mode (rule-based). "}
              {stores?.some(isStale) ? (
                <span className="font-semibold text-amber-700 dark:text-amber-300">
                  Store prices may be out of date. Confirm before buying.
                </span>
              ) : (
                "Uses live prices from 3 Jordanian stores"
              )}
            </p>
          </div>
        </div>
        {messages.length > 0 && (
          <button className="btn btn-ghost btn-sm" onClick={() => setMessages([])}>
            <RotateCcw className="h-4 w-4" /> New chat
          </button>
        )}
      </div>

      <div className="flex-1 space-y-5 overflow-y-auto py-6">
        {messages.length === 0 && (
          <div className="py-8 text-center">
            <Sparkles className="mx-auto h-10 w-10 text-brand-500" aria-hidden="true" />
            <h2 className="mt-3 text-xl font-bold">What are you building?</h2>
            <p className="mx-auto mt-1 max-w-md text-sm text-ink-500 dark:text-ink-400">
              Tell me your budget, what you'll use the PC for and any parts you already have. I'll suggest compatible parts
              with today's best prices. English or Arabic both work.
            </p>
            <div className="mx-auto mt-6 grid max-w-2xl gap-2 sm:grid-cols-2">
              {SUGGESTIONS.map((s) => (
                <button
                  key={s}
                  onClick={() => send(s)}
                  dir={ARABIC.test(s) ? "rtl" : "ltr"}
                  className="rounded-xl border border-ink-200 dark:border-ink-800 bg-white dark:bg-ink-900 px-4 py-3 text-left text-sm text-ink-700 transition-colors hover:border-brand-600 dark:text-ink-200 dark:hover:border-brand-400"
                >
                  {s}
                </button>
              ))}
            </div>
          </div>
        )}
        {messages.map((m, i) => (
          <div key={i} ref={i === messages.length - 1 ? latest : null}><Message message={m} /></div>
        ))}
        {busy && (
          <div className="flex gap-3">
            <div className="flex h-8 w-8 items-center justify-center rounded-full bg-brand-700 text-white"><Bot className="h-4 w-4" /></div>
            <div className="flex items-center gap-1 rounded-2xl rounded-tl-sm border border-ink-200 dark:border-ink-800 bg-white dark:bg-ink-900 px-4 py-3" aria-label="Assistant is typing">
              <span className="typing-dot h-2 w-2 rounded-full bg-ink-400" />
              <span className="typing-dot h-2 w-2 rounded-full bg-ink-400" />
              <span className="typing-dot h-2 w-2 rounded-full bg-ink-400" />
            </div>
          </div>
        )}
        {error && <p className="text-center text-sm text-rose-600 dark:text-rose-400">{error}</p>}
        <div ref={bottom} />
      </div>

      <form
        className="border-t border-ink-200 dark:border-ink-800 py-4"
        onSubmit={(e) => {
          e.preventDefault();
          send(input);
        }}
      >
        <div className="flex items-end gap-2 rounded-2xl border border-ink-300 dark:border-ink-700 bg-white p-2 focus-within:border-brand-600 focus-within:ring-2 focus-within:ring-brand-600/30 dark:bg-ink-900">
          <textarea
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                send(input);
              }
            }}
            dir="auto"
            rows={1}
            maxLength={2000}
            placeholder="e.g. Gaming PC for 1500 JOD"
            className="max-h-40 min-h-11 flex-1 resize-none self-center border-0 bg-transparent px-2 py-2.5 text-base focus:outline-none sm:text-sm"
            aria-label="Message"
          />
          <button className="btn btn-primary min-w-11 px-3" disabled={busy || !input.trim()} aria-label="Send">
            <Send className="h-4 w-4" />
          </button>
        </div>
        <p className="mt-2 text-center text-xs text-ink-500 dark:text-ink-400">The assistant can make mistakes. Check prices and compatibility before you buy.</p>
      </form>
    </div>
  );
}
