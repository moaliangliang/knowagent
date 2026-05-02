"use client";
import { useState, useEffect } from "react";
import { listDocuments, uploadDocument } from "@/lib/api";

interface Document {
  id: string;
  filename: string;
  status: string;
  created_at: string;
}

export default function DocumentList() {
  const [docs, setDocs] = useState<Document[]>([]);
  const [uploading, setUploading] = useState(false);

  const fetchDocs = async () => {
    try {
      const data = await listDocuments();
      setDocs(data);
    } catch (err) {
      console.error("Failed to fetch documents:", err);
    }
  };

  useEffect(() => {
    fetchDocs();
  }, []);

  const handleUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;

    setUploading(true);
    try {
      await uploadDocument(file);
      await fetchDocs();
    } catch (err) {
      console.error("Upload error:", err);
    } finally {
      setUploading(false);
      e.target.value = "";
    }
  };

  return (
    <div className="space-y-6">
      <div className="rounded-lg border border-dashed border-gray-300 p-6 text-center">
        <label className="cursor-pointer">
          <span className="text-sm font-medium text-blue-600 hover:text-blue-500">
            {uploading ? "Uploading..." : "Upload a document"}
          </span>
          <input
            type="file"
            accept=".pdf,.docx,.md,.txt,.html"
            onChange={handleUpload}
            disabled={uploading}
            className="hidden"
          />
          <p className="mt-1 text-xs text-gray-500">PDF, DOCX, Markdown, TXT, HTML</p>
        </label>
      </div>

      <div className="space-y-2">
        {docs.length === 0 && (
          <p className="text-sm text-gray-400">No documents uploaded yet.</p>
        )}
        {docs.map((doc) => (
          <div key={doc.id} className="flex items-center justify-between rounded-lg border bg-white px-4 py-3">
            <div>
              <p className="text-sm font-medium text-gray-900">{doc.filename}</p>
              <p className="text-xs text-gray-500">{new Date(doc.created_at).toLocaleString()}</p>
            </div>
            <span
              className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium ${
                doc.status === "ready"
                  ? "bg-green-100 text-green-800"
                  : doc.status === "processing"
                  ? "bg-yellow-100 text-yellow-800"
                  : doc.status === "failed"
                  ? "bg-red-100 text-red-800"
                  : "bg-gray-100 text-gray-800"
              }`}
            >
              {doc.status}
            </span>
          </div>
        ))}
      </div>
    </div>
  );
}
