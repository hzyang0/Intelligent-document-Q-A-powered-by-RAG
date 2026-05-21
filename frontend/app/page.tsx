'use client';

import { useState } from 'react';
import { BarChart3 } from 'lucide-react';
import DocumentPanel from '@/components/DocumentPanel';
import SessionPanel from '@/components/SessionPanel';
import ChatPanel from '@/components/ChatPanel';
import EvalPanel from '@/components/EvalPanel';

export default function Home() {
  const [selectedDocIds, setSelectedDocIds] = useState<string[]>([]);
  const [currentSessionId, setCurrentSessionId] = useState<number | null>(null);
  const [sessionRefresh, setSessionRefresh] = useState(0);
  const [showEval, setShowEval] = useState(false);

  const handleSessionCreated = (id: number) => {
    setCurrentSessionId(id);
    setSessionRefresh(n => n + 1);
  };

  return (
    <main className="flex h-screen overflow-hidden relative">
      <DocumentPanel
        selectedDocIds={selectedDocIds}
        onSelectionChange={setSelectedDocIds}
      />
      <SessionPanel
        currentSessionId={currentSessionId}
        onSelectSession={setCurrentSessionId}
        refreshTrigger={sessionRefresh}
      />
      <ChatPanel
        selectedDocIds={selectedDocIds}
        sessionId={currentSessionId}
        onSessionCreated={handleSessionCreated}
      />

      {/* 右上角悬浮：评测入口 */}
      <button
        onClick={() => setShowEval(true)}
        className="fixed top-4 right-4 z-40 flex items-center gap-2 px-3 py-2 bg-white border border-slate-200 rounded-lg shadow-sm hover:bg-slate-50 text-sm"
        title="评测系统"
      >
        <BarChart3 className="w-4 h-4 text-brand-600" />
        <span>评测</span>
      </button>

      {showEval && <EvalPanel onClose={() => setShowEval(false)} />}
    </main>
  );
}
