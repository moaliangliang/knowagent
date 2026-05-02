"use client";

import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";

interface MarkdownContentProps {
  content: string;
}

export default function MarkdownContent({ content }: MarkdownContentProps) {
  return (
    <div className="prose prose-sm prose-gray max-w-none prose-headings:mb-2 prose-headings:mt-4 prose-p:leading-7 prose-p:text-gray-800 prose-code:rounded prose-code:bg-gray-100 prose-code:px-1 prose-code:py-0.5 prose-code:text-sm prose-code:font-normal prose-pre:rounded-lg prose-pre:bg-[#1e1e1e] prose-pre:text-sm prose-a:text-blue-600 prose-strong:text-gray-900 prose-ol:pl-6 prose-ol:list-outside prose-ul:pl-6 prose-li:my-0.5 prose-table:text-sm prose-th:bg-gray-50 prose-th:px-3 prose-th:py-2 prose-td:px-3 prose-td:py-2 prose-hr:my-4">
      <ReactMarkdown remarkPlugins={[remarkGfm]}>{content}</ReactMarkdown>
    </div>
  );
}
