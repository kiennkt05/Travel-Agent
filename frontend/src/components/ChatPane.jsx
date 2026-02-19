
import { useState, forwardRef, useImperativeHandle, useRef } from "react"
import ReactMarkdown from "react-markdown"
import { Pencil, RefreshCw, Check, X, Square } from "lucide-react"
import Message from "./Message"
import Composer from "./Composer"
import { cls, timeAgo } from "../lib/utils"

function ThinkingMessage({ onPause, progress }) {
    const percentage = progress.total > 0
        ? Math.min(100, Math.round((progress.completed / progress.total) * 100))
        : 0;

    return (
        <Message role="assistant">
            <div className="flex flex-col gap-2 w-full max-w-md">
                <div className="flex items-center gap-3">
                    <div className="h-4 w-4 animate-spin rounded-full border-2 border-zinc-400 border-t-transparent"></div>
                    <span className="text-sm font-medium text-zinc-700 dark:text-zinc-300">
                        Agent is working... {progress.total > 0 && `(${progress.completed}/${progress.total})`}
                    </span>
                    <button
                        onClick={onPause}
                        className="ml-auto inline-flex items-center gap-1 rounded-full border border-zinc-300 px-2 py-1 text-xs text-zinc-600 hover:bg-zinc-50 dark:border-zinc-700 dark:text-zinc-400 dark:hover:bg-zinc-800"
                    >
                        <Square className="h-3 w-3" /> Stop
                    </button>
                </div>

                {progress.total > 0 && (
                    <div className="space-y-1.5">
                        <div className="h-1.5 w-full overflow-hidden rounded-full bg-zinc-100 dark:bg-zinc-800">
                            <div
                                className="h-full bg-zinc-900 transition-all duration-500 ease-out dark:bg-zinc-100"
                                style={{ width: `${percentage}%` }}
                            />
                        </div>
                        <p className="text-xs text-zinc-500 truncate min-h-[1.25rem]">
                            {progress.currentTask || "Preparing..."}
                        </p>
                    </div>
                )}
            </div>
        </Message>
    )
}

const ChatPane = forwardRef(function ChatPane(
    { conversation, onSend, onEditMessage, onResendMessage, isThinking, onPauseThinking, progress },
    ref,
) {
    const [editingId, setEditingId] = useState(null)
    const [draft, setDraft] = useState("")
    const [busy, setBusy] = useState(false)
    const composerRef = useRef(null)

    useImperativeHandle(
        ref,
        () => ({
            insertTemplate: (templateContent) => {
                composerRef.current?.insertTemplate(templateContent)
            },
            focus: () => {
                composerRef.current?.focus()
            }
        }),
        [],
    )

    // Logic to handle different message structures (array vs object) if needed
    const messages = conversation && Array.isArray(conversation.messages) ? conversation.messages : []

    // When no conversation is selected OR conversation is empty, show the Composer in start page mode
    if (!conversation || messages.length === 0) {
        return (
            <div className="flex h-full min-h-0 flex-1 flex-col">
                <Composer
                    ref={composerRef}
                    onSend={async (text) => {
                        if (!text.trim()) return
                        setBusy(true)
                        await onSend?.(text)
                        setBusy(false)
                    }}
                    busy={busy}
                    hasConversation={false}
                />
            </div>
        )
    }

    const count = messages.length || conversation.messageCount || 0

    function startEdit(m) {
        setEditingId(m.id)
        setDraft(m.content)
    }
    function cancelEdit() {
        setEditingId(null)
        setDraft("")
    }
    function saveEdit() {
        if (!editingId) return
        onEditMessage?.(editingId, draft)
        cancelEdit()
    }
    function saveAndResend() {
        if (!editingId) return
        onEditMessage?.(editingId, draft)
        onResendMessage?.(editingId)
        cancelEdit()
    }

    return (
        <div className="flex h-full min-h-0 flex-1 flex-col">
            <div className="flex-1 space-y-5 overflow-y-auto px-4 py-6 sm:px-8">
                <div className="mb-2 text-3xl font-serif tracking-tight sm:text-4xl md:text-5xl">
                    <span className="block leading-[1.05] font-sans text-2xl">{conversation.title}</span>
                </div>
                <div className="mb-4 text-sm text-zinc-500 dark:text-zinc-400">
                    Updated {timeAgo(conversation.updatedAt)} · {count} messages
                </div>

                {messages.length === 0 ? (
                    <div className="rounded-xl border border-dashed border-zinc-300 p-6 text-sm text-zinc-500 dark:border-zinc-700 dark:text-zinc-400">
                        No messages yet. Say hello to start.
                    </div>
                ) : (
                    <>
                        {messages.map((m) => (
                            <div key={m.id} className="space-y-2">
                                {editingId === m.id ? (
                                    <div className={cls("rounded-2xl border p-2", "border-zinc-200 dark:border-zinc-800")}>
                                        <textarea
                                            value={draft}
                                            onChange={(e) => setDraft(e.target.value)}
                                            className="w-full resize-y rounded-xl bg-transparent p-2 text-sm outline-none"
                                            rows={3}
                                        />
                                        <div className="mt-2 flex items-center gap-2">
                                            <button
                                                onClick={saveEdit}
                                                className="inline-flex items-center gap-1 rounded-full bg-zinc-900 px-3 py-1.5 text-xs text-white dark:bg-white dark:text-zinc-900"
                                            >
                                                <Check className="h-3.5 w-3.5" /> Save
                                            </button>
                                            <button
                                                onClick={saveAndResend}
                                                className="inline-flex items-center gap-1 rounded-full border px-3 py-1.5 text-xs"
                                            >
                                                <RefreshCw className="h-3.5 w-3.5" /> Save & Resend
                                            </button>
                                            <button
                                                onClick={cancelEdit}
                                                className="inline-flex items-center gap-1 rounded-full px-3 py-1.5 text-xs"
                                            >
                                                <X className="h-3.5 w-3.5" /> Cancel
                                            </button>
                                        </div>
                                    </div>
                                ) : (
                                    <Message role={m.role}>
                                        {m.role === "user" ? (
                                            <div className="whitespace-pre-wrap">{m.content}</div>
                                        ) : (
                                            <div className="prose prose-zinc dark:prose-invert max-w-none text-sm leading-relaxed">
                                                <ReactMarkdown
                                                    components={{
                                                        p: ({ node, ...props }) => <p className="mb-2 last:mb-0" {...props} />,
                                                        ul: ({ node, ...props }) => <ul className="list-disc pl-4 mb-2" {...props} />,
                                                        ol: ({ node, ...props }) => <ol className="list-decimal pl-4 mb-2" {...props} />,
                                                        li: ({ node, ...props }) => <li className="mb-1" {...props} />,
                                                        h1: ({ node, ...props }) => <h1 className="text-xl font-bold mb-2 mt-4" {...props} />,
                                                        h2: ({ node, ...props }) => <h2 className="text-lg font-bold mb-2 mt-3" {...props} />,
                                                        h3: ({ node, ...props }) => <h3 className="text-base font-bold mb-1 mt-2" {...props} />,
                                                        blockquote: ({ node, ...props }) => <blockquote className="border-l-4 border-zinc-300 dark:border-zinc-700 pl-4 italic my-2" {...props} />,
                                                        code: ({ node, inline, className, children, ...props }) => {
                                                            return inline ? (
                                                                <code className="bg-zinc-100 dark:bg-zinc-800 px-1 py-0.5 rounded font-mono text-xs" {...props}>
                                                                    {children}
                                                                </code>
                                                            ) : (
                                                                <code className="block bg-zinc-100 dark:bg-zinc-800 p-2 rounded font-mono text-xs overflow-x-auto my-2" {...props}>
                                                                    {children}
                                                                </code>
                                                            )
                                                        }
                                                    }}
                                                >
                                                    {m.content}
                                                </ReactMarkdown>
                                            </div>
                                        )}
                                        {m.role === "user" && (
                                            <div className="mt-1 flex gap-2 text-[11px] text-zinc-500">
                                                <button className="inline-flex items-center gap-1 hover:underline" onClick={() => startEdit(m)}>
                                                    <Pencil className="h-3.5 w-3.5" /> Edit
                                                </button>
                                                <button
                                                    className="inline-flex items-center gap-1 hover:underline"
                                                    onClick={() => onResendMessage?.(m.id)}
                                                >
                                                    <RefreshCw className="h-3.5 w-3.5" /> Resend
                                                </button>
                                            </div>
                                        )}
                                    </Message>
                                )}
                            </div>
                        ))}
                        {isThinking && <ThinkingMessage onPause={onPauseThinking} progress={progress} />}
                    </>
                )}
            </div>

            <Composer
                ref={composerRef}
                onSend={async (text) => {
                    if (!text.trim()) return
                    setBusy(true)
                    await onSend?.(text)
                    setBusy(false)
                }}
                busy={busy}
                hasConversation={true}
            />
        </div>
    )
})

export default ChatPane
