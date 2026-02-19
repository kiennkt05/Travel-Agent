
import React, { useEffect, useState, useMemo } from "react";
import axios from "axios";
import { useMediaQuery } from "react-responsive";
import Sidebar from "./Sidebar";
import ChatPane from "./ChatPane";
import Header from "./Header";
import { cls } from "../lib/utils";

const ChatApp = () => {
  // UI State
  const [isSidebarOpen, setIsSidebarOpen] = useState(false);
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false); // Desktop collapsed state
  const [collapsed, setCollapsed] = useState({
    pinned: true,
    recent: false,
    folders: true,
    templates: true,
  });
  const [theme, setTheme] = useState("light");
  const isDesktop = useMediaQuery({ minWidth: 768 });

  // Data State
  const [conversations, setConversations] = useState([]);
  const [selectedChatId, setSelectedChatId] = useState(null);
  const [currentMessages, setCurrentMessages] = useState([]);
  const [isWaiting, setIsWaiting] = useState(false);
  const [folders, setFolders] = useState([]);
  const [searchQuery, setSearchQuery] = useState("");
  const [progress, setProgress] = useState({ completed: 0, total: 0, currentTask: "" });

  // Derived State
  const formattedConversations = useMemo(() => {
    return conversations.map((c) => ({
      id: c.conversation_id,
      title: c.title || `Conversation ${c.conversation_id.substring(0, 8)}...`,
      updatedAt: c.updated_at || new Date().toISOString(), // Backend might not return this yet
      pinned: c.pinned || false,
      folder: c.folder || null,
      preview: c.preview || "No preview available",
      messageCount: c.message_count || 0,
      messages: c.conversation_id === selectedChatId ? currentMessages : [],
    }));
  }, [conversations, selectedChatId, currentMessages]);

  const activeConversation = useMemo(
    () => formattedConversations.find((c) => c.id === selectedChatId),
    [formattedConversations, selectedChatId]
  );

  const pinnedConversations = useMemo(
    () => formattedConversations.filter((c) => c.pinned),
    [formattedConversations]
  );

  const recentConversations = useMemo(
    () => formattedConversations.filter((c) => !c.pinned && !c.folder),
    [formattedConversations]
  );

  const folderCounts = useMemo(() => {
    const counts = {};
    formattedConversations.forEach((c) => {
      if (c.folder) {
        counts[c.folder] = (counts[c.folder] || 0) + 1;
      }
    });
    return counts;
  }, [formattedConversations]);

  // Effects
  useEffect(() => {
    if (theme === "dark") {
      document.documentElement.classList.add("dark");
    } else {
      document.documentElement.classList.remove("dark");
    }
  }, [theme]);

  // Fetch all conversations
  useEffect(() => {
    fetchConversations();
  }, []);

  // Fetch history when selected chat changes
  useEffect(() => {
    if (selectedChatId) {
      fetchHistory(selectedChatId);
    }
  }, [selectedChatId]);

  const fetchConversations = async () => {
    try {
      const response = await axios.get("http://localhost:5001/all_conversations");
      setConversations(response.data);
      if (response.data.length > 0 && !selectedChatId) {
        // Do not auto-select first conversation
        // setSelectedChatId(response.data[0].conversation_id);
      } else if (response.data.length === 0) {
        // Do not auto-create new conversation
        // startNewConversation();
      }
    } catch (error) {
      console.error("Error fetching conversations:", error);
    }
  };

  const fetchHistory = async (conversationId) => {
    try {
      const response = await axios.get(
        `http://localhost:5001/history?conversation_id=${conversationId}`
      );
      const historyData = response.data;
      const formatted = historyData.flatMap((chat, index) => [
        { id: `u-${index}`, role: "user", content: chat.input },
        { id: `b-${index}`, role: "assistant", content: chat.output },
      ]);
      setCurrentMessages(formatted);
    } catch (error) {
      console.error("Error fetching history:", error);
      setCurrentMessages([]);
    }
  };

  const startNewConversation = async () => {
    try {
      const response = await axios.get("http://localhost:5001/new_conversation");
      const newConv = {
        conversation_id: response.data.conversation_id,
        title: "New Conversation",
        updated_at: new Date().toISOString(),
      };
      setConversations((prev) => [newConv, ...prev]);
      setSelectedChatId(newConv.conversation_id);
      setCurrentMessages([]);
      return newConv.conversation_id; // Return ID for immediate use
    } catch (error) {
      console.error("Error creating new conversation:", error);
      return null;
    }
  };

  const handleSendMessage = async (text) => {
    let chatId = selectedChatId;

    if (!chatId) {
      chatId = await startNewConversation();
      if (!chatId) return; // Failed to create
    }

    // Optimistic update
    const userMsg = { id: Date.now(), role: "user", content: text };
    setCurrentMessages((prev) => [...prev, userMsg]);
    setIsWaiting(true);
    // Reset progress state
    setProgress({ completed: 0, total: 0, currentTask: "AI is thinking..." });

    try {
      const response = await fetch("http://localhost:5001/chat", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          message: text,
          conversation_id: chatId, // Use the resolved chatId
        }),
      });

      if (!response.ok) {
        throw new Error("Network response was not ok");
      }

      const data = await response.json();

      let finalBotResponse = "";
      if (data.error) {
        finalBotResponse = data.error;
      } else {
        finalBotResponse = data.response;
      }

      // Add bot message
      const botMsg = { id: Date.now() + 1, role: "assistant", content: finalBotResponse || "No response received." };
      setCurrentMessages((prev) => [...prev, botMsg]);

    } catch (error) {
      console.error("Error sending message:", error);
      setCurrentMessages((prev) => [
        ...prev,
        { id: Date.now() + 1, role: "assistant", content: "Error: Could not send message." },
      ]);
    } finally {
      setIsWaiting(false);
      setProgress({ completed: 0, total: 0, currentTask: "" });
    }
  };

  const handleDeleteConversation = async (id) => {
    try {
      await axios.delete(`http://localhost:5001/conversation`, {
        data: { conversation_id: id },
      });
      const newConvs = conversations.filter((c) => c.conversation_id !== id);
      setConversations(newConvs);

      if (selectedChatId === id) {
        if (newConvs.length > 0) {
          // Do not auto-select next conversation
          setSelectedChatId(null);
        } else {
          // Do not auto-create new conversation
          setSelectedChatId(null);
        }
      }
    } catch (error) {
      console.error("Error deleting conversation:", error);
    }
  };

  // UI Handlers
  const handleTogglePin = (id) => {
    // Backend doesn't support pinning yet, handling locally for session
    setConversations((prev) =>
      prev.map((c) =>
        c.conversation_id === id ? { ...c, pinned: !c.pinned } : c
      )
    );
  };

  const handleCreateFolder = (name) => {
    setFolders((prev) => [...prev, { id: Date.now().toString(), name }]);
  };

  return (
    <div className="flex h-screen w-full overflow-hidden bg-zinc-50 text-zinc-900 dark:bg-zinc-950 dark:text-zinc-100 font-sans">
      <Sidebar
        open={isSidebarOpen}
        onClose={() => setIsSidebarOpen(false)}
        sidebarCollapsed={sidebarCollapsed}
        setSidebarCollapsed={setSidebarCollapsed}
        theme={theme}
        setTheme={setTheme}
        collapsed={collapsed}
        setCollapsed={setCollapsed}
        conversations={formattedConversations}
        pinned={pinnedConversations}
        recent={recentConversations}
        folders={folders}
        folderCounts={folderCounts}
        selectedId={selectedChatId}
        onSelect={(id) => {
          setSelectedChatId(id);
          if (!isDesktop) setIsSidebarOpen(false);
        }}
        togglePin={handleTogglePin}
        query={searchQuery}
        setQuery={setSearchQuery}
        createFolder={handleCreateFolder}
        createNewChat={startNewConversation}
        onDeleteConversation={handleDeleteConversation}
      // createNewChat={() => startNewConversation()}
      />

      <div className="flex flex-1 flex-col min-w-0 bg-white dark:bg-zinc-950">
        <Header
          createNewChat={startNewConversation}
          sidebarCollapsed={!isSidebarOpen && !isDesktop} // Simple logic for mobile toggle
          setSidebarOpen={setIsSidebarOpen}
        />
        <main className="flex-1 overflow-hidden relative">
          <ChatPane
            conversation={activeConversation}
            onSend={handleSendMessage}
            isThinking={isWaiting}
            progress={progress}
            // placeholders for functions not yet implemented in backend
            onEditMessage={() => { }}
            onResendMessage={() => { }}
            onPauseThinking={() => setIsWaiting(false)}
          />
        </main>
      </div>
    </div>
  );
};

export default ChatApp;
