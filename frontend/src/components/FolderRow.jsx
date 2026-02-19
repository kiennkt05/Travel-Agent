
import { useState } from "react"
import { FolderIcon, ChevronRight, ChevronDown, MoreHorizontal, Edit3, Trash2 } from "lucide-react"
import { Popover, PopoverContent, PopoverTrigger } from "./ui/popover"
import ConversationRow from "./ConversationRow"
import { motion, AnimatePresence } from "framer-motion"

export default function FolderRow({
    name,
    count,
    conversations = [],
    selectedId,
    onSelect,
    togglePin,
    onDeleteFolder,
    onRenameFolder,
    onDeleteConversation,
}) {
    const [isExpanded, setIsExpanded] = useState(false)
    const [open, setOpen] = useState(false)

    const handleToggle = () => {
        setIsExpanded(!isExpanded)
    }

    const handleRename = (e) => {
        e.stopPropagation()
        const newName = prompt(`Rename folder "${name}" to:`, name)
        if (newName && newName.trim() && newName !== name) {
            onRenameFolder?.(name, newName.trim())
        }
        setOpen(false)
    }

    const handleDelete = (e) => {
        e.stopPropagation()
        if (
            confirm(
                `Are you sure you want to delete the folder "${name}"? This will move all conversations to the root level.`,
            )
        ) {
            onDeleteFolder?.(name)
        }
        setOpen(false)
    }

    return (
        <div className="group">
            <div className="flex items-center justify-between rounded-lg px-2 py-2 text-sm hover:bg-zinc-100 dark:hover:bg-zinc-800">
                <button onClick={handleToggle} className="flex items-center gap-2 flex-1 text-left">
                    {isExpanded ? (
                        <ChevronDown className="h-4 w-4 text-zinc-500" />
                    ) : (
                        <ChevronRight className="h-4 w-4 text-zinc-500" />
                    )}
                    <FolderIcon className="h-4 w-4" />
                    <span className="truncate">{name}</span>
                </button>

                <div className="flex items-center gap-1">
                    <span className="rounded-md bg-zinc-100 px-1.5 py-0.5 text-[11px] text-zinc-600 dark:bg-zinc-800 dark:text-zinc-300">
                        {count}
                    </span>

                    <div
                        onClick={(e) => e.stopPropagation()}
                        onKeyDown={(e) => e.stopPropagation()}
                    >
                        <Popover open={open} onOpenChange={setOpen}>
                            <PopoverTrigger asChild>
                                <button
                                    className={
                                        "opacity-0 group-hover:opacity-100 p-1 rounded hover:bg-zinc-200 dark:hover:bg-zinc-700 transition-opacity " +
                                        (open ? "opacity-100 bg-zinc-200 dark:bg-zinc-700" : "")
                                    }
                                >
                                    <MoreHorizontal className="h-3 w-3" />
                                </button>
                            </PopoverTrigger>
                            <PopoverContent align="end" className="w-36 p-1">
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
                </div>
            </div>

            <AnimatePresence>
                {isExpanded && (
                    <motion.div
                        initial={{ height: 0, opacity: 0 }}
                        animate={{ height: "auto", opacity: 1 }}
                        exit={{ height: 0, opacity: 0 }}
                        className="overflow-hidden"
                    >
                        <div className="ml-6 space-y-1 py-1">
                            {conversations.map((conversation) => (
                                <ConversationRow
                                    key={conversation.id}
                                    data={conversation}
                                    active={conversation.id === selectedId}
                                    onSelect={() => onSelect(conversation.id)}
                                    onTogglePin={() => togglePin(conversation.id)}
                                    onDelete={onDeleteConversation}
                                    showMeta
                                />
                            ))}
                            {conversations.length === 0 && (
                                <div className="px-2 py-2 text-xs text-zinc-500 dark:text-zinc-400">
                                    No conversations in this folder
                                </div>
                            )}
                        </div>
                    </motion.div>
                )}
            </AnimatePresence>
        </div>
    )
}
