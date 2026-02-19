
import { useRef, useState, forwardRef, useImperativeHandle, useEffect } from "react"
import { Send, Loader2, Plus, Mic } from "lucide-react"
import ComposerActionsPopover from "./ComposerActionsPopover"
import { cls } from "../lib/utils"

const Composer = forwardRef(function Composer({ onSend, busy, hasConversation = true }, ref) {
    const [value, setValue] = useState("")
    const [sending, setSending] = useState(false)
    const [lineCount, setLineCount] = useState(1)
    const inputRef = useRef(null)
    const startPageInputRef = useRef(null)

    useEffect(() => {
        if (inputRef.current) {
            const textarea = inputRef.current
            const lineHeight = 24
            const minHeight = 24

            textarea.style.height = "auto"
            const scrollHeight = textarea.scrollHeight
            const calculatedLines = Math.max(1, Math.ceil(scrollHeight / lineHeight))

            setLineCount(calculatedLines)

            if (calculatedLines <= 12) {
                textarea.style.height = `${Math.max(minHeight, scrollHeight)}px`
                textarea.style.overflowY = "hidden"
            } else {
                textarea.style.height = `${12 * lineHeight}px`
                textarea.style.overflowY = "auto"
            }
        }
    }, [value])

    useImperativeHandle(
        ref,
        () => ({
            insertTemplate: (templateContent) => {
                setValue((prev) => {
                    const newValue = prev ? `${prev}\n\n${templateContent}` : templateContent
                    setTimeout(() => {
                        inputRef.current?.focus()
                        const length = newValue.length
                        inputRef.current?.setSelectionRange(length, length)
                    }, 0)
                    return newValue
                })
            },
            focus: () => {
                inputRef.current?.focus()
            },
        }),
        [],
    )

    async function handleSend() {
        if (!value.trim() || sending) return
        setSending(true)
        try {
            await onSend?.(value)
            setValue("")
            inputRef.current?.focus()
        } finally {
            setSending(false)
        }
    }

    const hasContent = value.trim().length > 0

    // Start page view when no conversation is selected
    if (!hasConversation) {
        return (
            <div className="flex h-full w-full flex-col items-center justify-center px-4 py-8">
                <div className="w-full max-w-2xl">
                    {/* Title */}
                    <div className="mb-8 text-center">
                        <h1 className="text-4xl font-semibold text-zinc-900 dark:text-zinc-50 sm:text-5xl">
                            How can I help you today?
                        </h1>
                    </div>

                    {/* Input */}
                    <form
                        onSubmit={(e) => {
                            e.preventDefault()
                            if (value.trim()) {
                                handleSend()
                            }
                        }}
                        className="w-full"
                    >
                        <div className="relative">
                            <input
                                ref={startPageInputRef}
                                type="text"
                                value={value}
                                onChange={(e) => setValue(e.target.value)}
                                onKeyDown={(e) => {
                                    if (e.key === "Enter" && !e.shiftKey) {
                                        e.preventDefault()
                                        if (value.trim()) {
                                            handleSend()
                                        }
                                    }
                                }}
                                placeholder="Ask anything"
                                className="w-full rounded-2xl border border-zinc-200 bg-white px-5 py-4 text-base text-zinc-900 placeholder-zinc-400 shadow-sm transition-all duration-200 focus:border-zinc-400 focus:outline-none focus:ring-0 dark:border-zinc-700 dark:bg-zinc-900 dark:text-zinc-50 dark:placeholder-zinc-500 dark:focus:border-zinc-600"
                                autoFocus
                            />
                            <button
                                type="submit"
                                disabled={!value.trim() || sending || busy}
                                className="absolute right-2 top-1/2 -translate-y-1/2 rounded-lg p-2 text-zinc-400 transition-colors duration-200 hover:text-zinc-600 disabled:opacity-50 dark:text-zinc-500 dark:hover:text-zinc-300"
                                aria-label="Send message"
                            >
                                {sending || busy ? <Loader2 className="h-5 w-5 animate-spin" /> : <Send className="h-5 w-5" />}
                            </button>
                        </div>
                    </form>
                </div>
            </div>
        )
    }

    return (
        <div className="border-t border-zinc-200/60 p-4 dark:border-zinc-800">
            <div
                className={cls(
                    "mx-auto flex flex-col rounded-3xl border bg-white shadow-sm dark:bg-zinc-950 transition-all duration-200",
                    "max-w-3xl border-zinc-200 dark:border-zinc-800",
                )}
            >
                {/* Textarea area - grows upward */}
                <div className="flex-1 px-4 pt-4 pb-2">
                    <textarea
                        ref={inputRef}
                        value={value}
                        onChange={(e) => setValue(e.target.value)}
                        placeholder="How can I help you today?"
                        rows={1}
                        className={cls(
                            "w-full resize-none bg-transparent text-sm outline-none placeholder:text-zinc-400 transition-all duration-200",
                            "min-h-[24px] text-left leading-6",
                        )}
                        onKeyDown={(e) => {
                            if (e.key === "Enter" && !e.shiftKey) {
                                e.preventDefault()
                                handleSend()
                            }
                        }}
                    />
                </div>

                {/* Bottom toolbar: + on left, mic/send on right */}
                <div className="flex items-center justify-between px-3 pb-3">
                    <ComposerActionsPopover>
                        <button
                            className="inline-flex shrink-0 items-center justify-center rounded-full p-2 text-zinc-500 hover:bg-zinc-100 hover:text-zinc-700 dark:text-zinc-400 dark:hover:bg-zinc-800 dark:hover:text-zinc-300 transition-colors"
                            title="Add attachment"
                        >
                            <Plus className="h-5 w-5" />
                        </button>
                    </ComposerActionsPopover>

                    <div className="flex items-center gap-1 shrink-0">
                        <button
                            className="inline-flex items-center justify-center rounded-full p-2 text-zinc-400 hover:bg-zinc-100 hover:text-zinc-600 dark:hover:bg-zinc-800 dark:hover:text-zinc-300 transition-colors"
                            title="Voice input"
                        >
                            <Mic className="h-5 w-5" />
                        </button>
                        <button
                            onClick={handleSend}
                            disabled={sending || busy || !hasContent}
                            className={cls(
                                "inline-flex shrink-0 items-center justify-center rounded-full p-2.5 transition-colors",
                                hasContent
                                    ? "bg-zinc-900 text-white hover:bg-zinc-800 dark:bg-white dark:text-zinc-900 dark:hover:bg-zinc-200"
                                    : "bg-zinc-200 text-zinc-400 dark:bg-zinc-800 dark:text-zinc-600 cursor-not-allowed",
                            )}
                        >
                            {sending || busy ? <Loader2 className="h-5 w-5 animate-spin" /> : <Send className="h-5 w-5" />}
                        </button>
                    </div>
                </div>
            </div>

            <div className="mx-auto mt-2 max-w-3xl px-1 text-center text-[11px] text-zinc-400 dark:text-zinc-500">
                AI can make mistakes. Check important info.
            </div>
        </div>
    )
})

export default Composer
