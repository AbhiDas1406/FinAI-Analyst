// frontend/src/App.jsx
import { useState, useRef } from "react";
import axios from "axios";
import "./App.css"; // Assuming you keep App.css or remove this line if not using it

// Determine the backend URL. In development with Vite,
// requests to /api will be proxied to the backend (configured in vite.config.js)
// In production, adjust this based on your deployment setup.
// Using a proxy is simplest for local development.
const BACKEND_URL = import.meta.env.VITE_BACKEND_URL || "/api"; // Default to /api for proxy

function App() {
  const [sessionId, setSessionId] = useState(null);
  const [summary, setSummary] = useState(null);
  const [structuredReference, setStructuredReference] = useState(null);
  const [chatHistory, setChatHistory] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const fileInputRef = useRef(null);
  const queryInputRef = useRef(null);

  const handleFileUpload = async () => {
    setError(null); // Clear previous errors
    setLoading(true);
    setSessionId(null); // Reset session on new upload
    setSummary(null);
    setStructuredReference(null);
    setChatHistory([]); // Clear chat history

    const file = fileInputRef.current.files[0];
    if (!file) {
      setError("Please select a file to upload.");
      setLoading(false);
      return;
    }

    const formData = new FormData();
    formData.append("file", file);

    try {
      // Post to the backend /upload endpoint
      const response = await axios.post(`${BACKEND_URL}/upload`, formData, {
        headers: {
          "Content-Type": "multipart/form-data",
        },
      });

      const data = response.data;
      setSessionId(data.session_id);
      setSummary(data.summary);
      setStructuredReference(data.structured_reference);
      setLoading(false);
      console.log("Upload successful:", data);
    } catch (err) {
      console.error("Upload failed:", err);
      setError(`Upload failed: ${err.response?.data?.detail || err.message}`);
      setLoading(false);
    }
  };

  const handleQuerySubmit = async (e) => {
    e.preventDefault();
    setError(null); // Clear previous errors
    setLoading(true);

    const query = queryInputRef.current.value.trim();
    if (!query) {
      setError("Please enter a query.");
      setLoading(false);
      return;
    }

    if (!sessionId) {
      setError("No active session. Please upload a file first.");
      setLoading(false);
      return;
    }

    // Add user query to chat history immediately
    const newUserMessage = { type: "user", text: query };
    setChatHistory((prev) => [...prev, newUserMessage]);
    queryInputRef.current.value = ""; // Clear input field

    try {
      // Post to the backend /analyze endpoint
      const response = await axios.post(`${BACKEND_URL}/analyze`, {
        session_id: sessionId,
        query: query,
      });

      const data = response.data;
      console.log("Analysis response:", data);

      // Add AI response to chat history.
      // In Phase 4, we'll format the result. For now, display raw result or error.
      const aiResponseText = data.error
        ? `Error: ${data.error}`
        : `Result:\n${data.result}\n\nCode Executed:\n${data.code_executed}`; // Display raw result and code for now

      const newAiMessage = { type: "ai", text: aiResponseText };
      setChatHistory((prev) => [...prev, newAiMessage]);

      setLoading(false);
    } catch (err) {
      console.error("Analysis failed:", err);
      const errorMessage = `Analysis failed: ${
        err.response?.data?.detail || err.message
      }`;
      setError(errorMessage);

      // Add an error message to the chat history if the API call itself failed
      const newAiMessage = { type: "ai", text: `Error: ${errorMessage}` };
      setChatHistory((prev) => [...prev, newAiMessage]);

      setLoading(false);
    }
  };

  return (
    <div className="container">
      <h1>DataBot</h1>

      <div className="upload-section">
        <h2>Upload Data</h2>
        <input type="file" accept=".csv, .xls, .xlsx" ref={fileInputRef} />
        <button onClick={handleFileUpload} disabled={loading}>
          {loading ? "Uploading..." : "Upload File"}
        </button>
        {error && <p className="error">{error}</p>}
        {sessionId && (
          <p>
            Active Session ID: <strong>{sessionId}</strong>
          </p>
        )}

        {summary && (
          <div className="summary-details">
            <h3>Data Summary:</h3>
            <pre>{JSON.stringify(summary, null, 2)}</pre>
          </div>
        )}
        {structuredReference && (
          <div className="reference-details">
            <h3>Structured Reference (from LLM):</h3>
            <pre>{JSON.stringify(structuredReference, null, 2)}</pre>
          </div>
        )}
      </div>

      {sessionId && ( // Only show chat if a session is active
        <div className="chat-section">
          <h2>Chat with DataBot</h2>
          <div className="chat-box">
            {chatHistory.map((msg, index) => (
              <div key={index} className={`message ${msg.type}-message`}>
                {msg.type === "user" ? "You: " : "Bot: "}
                {msg.text}
              </div>
            ))}
          </div>
          <form onSubmit={handleQuerySubmit} className="input-area">
            <input
              type="text"
              ref={queryInputRef}
              placeholder="Ask a question about the data..."
              disabled={loading}
            />
            <button type="submit" disabled={loading}>
              {loading ? "Sending..." : "Send"}
            </button>
          </form>
        </div>
      )}
    </div>
  );
}

export default App;
