'use client';

import { useState } from 'react';
import DocumentPanel from '@/components/DocumentPanel';
import ChatPanel from '@/components/ChatPanel';

export default function Home() {
  const [selectedDocIds, setSelectedDocIds] = useState<string[]>([]);

  return (
    <main className="flex h-screen overflow-hidden">
      <DocumentPanel
        selectedDocIds={selectedDocIds}
        onSelectionChange={setSelectedDocIds}
      />
      <ChatPanel selectedDocIds={selectedDocIds} />
    </main>
  );
}
