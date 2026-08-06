import React, { useState } from 'react';

export default function ChatWidget({ API_BASE_URL }) {
    const [isChatOpen, setIsChatOpen] = useState(false);
    const [chatQuery, setChatQuery] = useState('');
    const [chatHistory, setChatHistory] = useState([{ role: 'agent', text: 'Hello! Ask me any compliance or policy questions.' }]);
    const [isChatting, setIsChatting] = useState(false);
    const [sessionId] = useState(() => Math.random().toString(36).substring(2, 15));

    const handleAskCompliance = async () => {
        if (!chatQuery.trim()) return;
        const newHistory = [...chatHistory, { role: 'user', text: chatQuery }];
        setChatHistory(newHistory); setChatQuery(''); setIsChatting(true);
        try {
            const res = await fetch(`${API_BASE_URL}/ask`, {
                method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ question: chatQuery, session_id: sessionId })
            });
            if (!res.ok) throw new Error(`HTTP Error ${res.status}`);
            const data = await res.json();
            setChatHistory([...newHistory, { role: 'agent', text: data.answer || "No response received." }]);
        } catch (err) { setChatHistory([...newHistory, { role: 'agent', text: 'Error connecting to RAG agent.' }]); }
        finally { setIsChatting(false); }
    };

    return (
        <div className="fixed bottom-6 right-6 z-40 flex flex-col items-end">
            {isChatOpen && (
                <div className="bg-slate-950 border border-slate-700 rounded-xl shadow-2xl w-80 sm:w-96 h-[28rem] mb-4 flex flex-col overflow-hidden animate-in slide-in-from-bottom-5 fade-in duration-200">
                    <div className="bg-slate-900 p-3 border-b border-slate-800 flex justify-between items-center">
                        <div className="flex items-center gap-2"><span className="text-xl">🤖</span><span className="font-bold text-emerald-400 text-sm">Policy Agent</span></div>
                        <button onClick={() => setIsChatOpen(false)} className="text-slate-400 hover:text-white text-xl leading-none">&times;</button>
                    </div>
                    <div className="flex-1 overflow-y-auto p-4 space-y-4 bg-slate-950">
                        {chatHistory.map((msg, idx) => (
                            <div key={idx} className={`flex ${msg.role === 'user' ? 'justify-end' : 'justify-start'}`}>
                                <div className={`p-3 rounded-lg text-xs leading-relaxed max-w-[85%] ${msg.role === 'user' ? 'bg-emerald-900/40 text-emerald-100 border border-emerald-800/50 rounded-br-none' : 'bg-slate-800/80 text-slate-300 border border-slate-700 rounded-bl-none'}`}>{msg.text}</div>
                            </div>
                        ))}
                        {isChatting && (
                            <div className="flex justify-start"><div className="p-3 rounded-lg text-xs bg-slate-800/50 text-slate-400 border border-slate-700/50 rounded-bl-none flex items-center gap-2"><span className="w-2 h-2 bg-emerald-500 rounded-full animate-pulse"></span> Agent is analyzing policy...</div></div>
                        )}
                    </div>
                    <div className="p-3 bg-slate-900 border-t border-slate-800">
                        <form onSubmit={(e) => { e.preventDefault(); handleAskCompliance(); }} className="flex gap-2">
                            <input type="text" value={chatQuery} onChange={(e) => setChatQuery(e.target.value)} placeholder="Ask a policy question..." className="flex-1 bg-slate-950 text-slate-200 text-xs border border-slate-700 rounded-md px-3 py-2 focus:outline-none focus:border-emerald-500" />
                            <button type="submit" disabled={isChatting || !chatQuery.trim()} className="bg-emerald-600 hover:bg-emerald-500 disabled:bg-emerald-800/50 text-slate-950 px-4 rounded-md text-xs font-bold">Send</button>
                        </form>
                    </div>
                </div>
            )}
            <button onClick={() => setIsChatOpen(!isChatOpen)} className="bg-emerald-600 hover:bg-emerald-500 shadow-lg shadow-emerald-900/30 text-slate-950 rounded-full p-4 transition-transform hover:scale-105 flex items-center justify-center">
                <svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="m3 21 1.9-5.7a8.5 8.5 0 1 1 3.8 3.8z" /></svg>
            </button>
        </div>
    );
}