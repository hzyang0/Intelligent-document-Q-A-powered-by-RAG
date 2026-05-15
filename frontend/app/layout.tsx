import './globals.css';
import type { Metadata } from 'next';

export const metadata: Metadata = {
  title: 'DocuChat - 智能文档问答',
  description: 'AI-powered document Q&A with RAG',
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="zh">
      <body>{children}</body>
    </html>
  );
}
