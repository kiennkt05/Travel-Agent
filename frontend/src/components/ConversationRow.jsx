
import { useState } from "react"
import { MoreHorizontal, Pin, Edit3, Trash2 } from "lucide-react"
import { cls, timeAgo } from "../lib/utils"
import { Popover, PopoverContent, PopoverTrigger } from "./ui/popover"

export default function ConversationRow({ data, active, onSelect, onTogglePin, onDelete, onRename, showMeta }) {
    const [open, setOpen] = useState(false)
    const count = Array.isArray(data.messages) ? data.messages.length : (data.messageCount || 0)

    const handlePin = (e) => {
        e.stopPropagation()
        onTogglePin?.()
        setOpen(false)
    }

    const handleRename = (e) => {
        e.stopPropagation()
        const newName = prompt(`Rename chat "${data.title}" to:`, data.title)
        if (newName && newName.trim() && newName !== data.title) {
            onRename?.(data.id, newName.trim())
        }
        setOpen(false)
    }

    const handleDelete = (e) => {
        e.stopPropagation()
        if (confirm(`Are you sure you want to delete "${data.title}"?`)) {
            onDelete?.(data.id)
        }
        setOpen(false)
    }

    return (
        <div className="group relative">
            <button
                onClick={onSelect}
                className={cls(
                    "-mx-1 flex w-[calc(100%+8px)] items-center gap-2 rounded-lg px-2 py-2 text-left transition-colors",
                    active
                        ? "bg-zinc-100 text-zinc-900 dark:bg-zinc-800/60 dark:text-zinc-100"
                        : "hover:bg-zinc-100 dark:hover:bg-zinc-800",
                )}
                title={data.title}
            >
                <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-2">
                        {data.pinned && <Pin className="h-3 w-3 shrink-0 text-zinc-500 dark:text-zinc-400" />}
                        <span className="truncate text-sm font-medium tracking-tight">{data.title}</span>
                        <span className="shrink-0 text-[11px] text-zinc-500 dark:text-zinc-400">{timeAgo(data.updatedAt)}</span>
                    </div>
                    {showMeta && <div className="mt-0.5 text-[11px] text-zinc-500 dark:text-zinc-400">{count} messages</div>}
                </div>

                <div
                    onClick={(e) => e.stopPropagation()}
                    onKeyDown={(e) => e.stopPropagation()}
                >
                    <Popover open={open} onOpenChange={setOpen}>
                        <PopoverTrigger asChild>
                            <div
                                role="button"
                                tabIndex={0}
                                className={cls(
                                    "rounded-md p-1 text-zinc-500 transition hover:bg-zinc-200/50 dark:text-zinc-300 dark:hover:bg-zinc-700/60",
                                    open ? "opacity-100 bg-zinc-200/50 dark:bg-zinc-700/60" : "opacity-0 group-hover:opacity-100"
                                )}
                            >
                                <MoreHorizontal className="h-4 w-4" />
                            </div>
                        </PopoverTrigger>
                        <PopoverContent align="end" className="w-36 p-1">
                            <button
                                onClick={handlePin}
                                className="w-full px-2 py-1.5 text-left text-xs hover:bg-zinc-100 dark:hover:bg-zinc-800 flex items-center gap-2 rounded-sm"
                            >
                                {data.pinned ? (
                                    <>
                                        <Pin className="h-3 w-3" />
                                        Unpin
                                    </>
                                ) : (
                                    <>
                                        <Pin className="h-3 w-3" />
                                        Pin
                                    </>
                                )}
                            </button>
                            <button
                                onClick={handleRename}
                                className="w-full px-2 py-1.5 text-left text-xs hover:bg-zinc-100 dark:hover:bg-zinc-800 flex items-center gap-2 rounded-sm"
                            >
                                <Edit3 className="h-3 w-3" />
                                Rename
                            </button>
                            <button
                                onClick={handleDelete}
                                className="w-full px-2 py-1.5 text-left text-xs text-red-600 hover:bg-zinc-100 dark:hover:bg-zinc-800 flex items-center gap-2 rounded-sm"
                            >
                                <Trash2 className="h-3 w-3" />
                                Delete
                            </button>
                        </PopoverContent>
                    </Popover>
                </div>
            </button>
        </div>
    )
}
