import React, { useState, useRef, useEffect } from "react";
import axios from "axios";

export default function CoxBotWidget() {
  const [isOpen, setIsOpen] = useState(false);
  const [messages, setMessages] = useState([
    {
      sender: "bot",
      text: "Hello! Welcome to Cox's Bazar 🏖️\nI'm CoxBot, your AI travel assistant. How can I help you today?",
    },
  ]);
  const [inputMessage, setInputMessage] = useState("");
  const [loading, setLoading] = useState(false);
  const [sessionId, setSessionId] = useState("session-" + Date.now());

  const messagesEndRef = useRef(null);
  const isMounted = useRef(true);

  // Track mounted state to prevent state updates on unmounted component
  useEffect(() => {
    isMounted.current = true;
    return () => {
      isMounted.current = false;
    };
  }, []);

  // Auto-scroll chat to the latest message
  useEffect(() => {
    if (isOpen && messagesEndRef.current) {
      try {
        messagesEndRef.current.scrollIntoView({ behavior: "smooth" });
      } catch (e) {
        // Ignore scroll errors
      }
    }
  }, [messages, isOpen, loading]);

  // ✅ Safely extract text from any backend response
  const extractBotText = (data) => {
    try {
      if (data == null) return "I couldn't generate a response.";
      if (typeof data === "string") return data;
      if (typeof data === "object") {
        const candidate =
          data.ai_answer || data.response || data.answer || data.message || data.text;
        if (candidate) {
          return typeof candidate === "string" ? candidate : extractBotText(candidate);
        }
        return "I received an unexpected response format.";
      }
      return String(data);
    } catch (e) {
      return "Sorry, I had trouble understanding the response.";
    }
  };

  // ✅ Send message handler - put this HERE in the component
  const handleSendMessage = async (e) => {
    if (e) {
      e.preventDefault();
      e.stopPropagation();
    }

    const userText = inputMessage.trim();
    if (!userText || loading) return;

    setInputMessage("");
    setMessages((prev) => [...prev, { sender: "user", text: userText }]);
    setLoading(true);

    try {
      // ✅ Send as JSON body
      const response = await axios.post(
        "http://127.0.0.1:8000/api/v1/chat",
        {
          message: userText,
          session_id: sessionId,
        },
        {
          headers: { "Content-Type": "application/json" },
          timeout:120000, // 60s for AI responses
        }
      );

      if (!isMounted.current) return;

      // ✅ Extract response - backend returns {response: "...", ...}
      const botReply = extractBotText(response.data);

      setMessages((prev) => [...prev, { sender: "bot", text: botReply }]);

      if (response.data?.session_id) {
        setSessionId(response.data.session_id);
      }
    } catch (err) {
      console.error("❌ CoxBot API Error:", err);

      if (!isMounted.current) return;

      let errorMessage = "Could not connect to CoxBot server.";

      if (err.code === "ECONNABORTED") {
        errorMessage = "⏱️ Request timed out. The AI is taking too long.";
      } else if (err.response?.status === 422) {
        errorMessage = "❌ Invalid request format. Please try again.";
      } else if (err.response?.data?.detail) {
        const detail = err.response.data.detail;
        if (typeof detail === "string") {
          errorMessage = detail;
        }
      }

      setMessages((prev) => [
        ...prev,
        { sender: "bot", text: `⚠️ ${errorMessage}` },
      ]);
    } finally {
      if (isMounted.current) {
        setLoading(false);
      }
    }
  };

  return (
    <div className="fixed bottom-6 right-6 z-50 font-sans">
      {/* FLOATING TOGGLE BUTTON */}
      {!isOpen && (
        <button
          type="button"
          onClick={() => setIsOpen(true)}
          className="flex items-center gap-2 bg-gradient-to-r from-cyan-500 to-blue-600 hover:from-cyan-400 hover:to-blue-500 text-slate-950 font-extrabold px-5 py-3.5 rounded-full shadow-2xl shadow-cyan-500/30 transition transform hover:scale-105"
        >
          <span className="text-xl">🤖</span>
          <span>Chat with CoxBot</span>
        </button>
      )}

      {/* CHAT POPUP WINDOW */}
      {isOpen && (
        <div className="w-[360px] sm:w-[400px] h-[520px] bg-slate-900 border border-slate-800 rounded-2xl shadow-2xl flex flex-col overflow-hidden">
          {/* HEADER */}
          <div className="bg-slate-950 px-5 py-4 border-b border-slate-800 flex justify-between items-center">
            <div className="flex items-center gap-3">
              <div className="w-8 h-8 rounded-lg bg-gradient-to-tr from-cyan-500 to-blue-600 flex items-center justify-center font-bold text-sm text-slate-950 shadow-md">
                🤖
              </div>
              <div>
                <h3 className="font-bold text-sm text-slate-100">CoxBot AI</h3>
                <p className="text-[10px] text-cyan-400 font-medium">
                  ● Online • Travel Assistant
                </p>
              </div>
            </div>
            <button
              type="button"
              onClick={() => setIsOpen(false)}
              className="text-slate-400 hover:text-white text-lg font-bold p-1 rounded-lg transition"
            >
              ✕
            </button>
          </div>

          {/* MESSAGES LIST */}
          <div className="flex-1 p-4 overflow-y-auto space-y-3.5 bg-slate-950/50">
            {messages.map((msg, idx) => (
              <div
                key={idx}
                className={`flex ${
                  msg.sender === "user" ? "justify-end" : "justify-start"
                }`}
              >
                <div
                  className={`max-w-[82%] px-4 py-2.5 rounded-2xl text-xs leading-relaxed whitespace-pre-line shadow-md ${
                    msg.sender === "user"
                      ? "bg-cyan-500 text-slate-950 font-semibold rounded-br-none"
                      : "bg-slate-800 text-slate-200 border border-slate-700/80 rounded-bl-none"
                  }`}
                >
                  {typeof msg.text === "object" && msg.text !== null
                    ? JSON.stringify(msg.text, null, 2)
                    : String(msg.text || "")}
                </div>
              </div>
            ))}

            {/* TYPING INDICATOR */}
            {loading && (
              <div className="flex justify-start">
                <div className="bg-slate-800 border border-slate-700/80 text-slate-400 px-4 py-2.5 rounded-2xl rounded-bl-none text-xs flex items-center gap-2">
                  <div className="w-2 h-2 bg-cyan-400 rounded-full animate-pulse"></div>
                  <span>CoxBot is thinking...</span>
                </div>
              </div>
            )}
            <div ref={messagesEndRef} />
          </div>

          {/* INPUT FORM */}
          <form
            onSubmit={handleSendMessage}
            className="p-3 bg-slate-950 border-t border-slate-800 flex items-center gap-2"
          >
            <input
              type="text"
              placeholder="Ask CoxBot about beaches, hotels..."
              value={inputMessage}
              onChange={(e) => setInputMessage(e.target.value)}
              disabled={loading}
              className="flex-1 bg-slate-900 border border-slate-800 rounded-xl px-4 py-2.5 text-xs text-slate-100 placeholder-slate-500 focus:outline-none focus:border-cyan-500 transition disabled:opacity-50"
            />
            <button
              type="submit"
              disabled={loading || !inputMessage.trim()}
              className={`px-4 py-2.5 rounded-xl text-xs font-bold transition shadow-lg ${
                inputMessage.trim() && !loading
                  ? "bg-cyan-500 hover:bg-cyan-400 text-slate-950 shadow-cyan-500/20"
                  : "bg-slate-800 text-slate-500 cursor-not-allowed"
              }`}
            >
              Send
            </button>
          </form>
        </div>
      )}
    </div>
  );
}
