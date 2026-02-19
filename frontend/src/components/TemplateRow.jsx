
import { useState } from "react"
import { FileText, MoreHorizontal, Copy, Edit3, Trash2 } from "lucide-react"
import { Popover, PopoverContent, PopoverTrigger } from "./ui/popover"

export default function TemplateRow({ template, onUseTemplate, onEditTemplate, onRenameTemplate, onDeleteTemplate }) {
    const [open, setOpen] = useState(false)

    const handleUse = (e) => {
        // e.stopPropagation() is handled by the button click
        onUseTemplate?.(template)
        setOpen(false)
    }

    const handleEdit = (e) => {
        e.stopPropagation()
        onEditTemplate?.(template)
        setOpen(false)
    }

    const handleRename = (e) => {
        e.stopPropagation()
        const newName = prompt(`Rename template "${template.name}" to:`, template.name)
        if (newName && newName.trim() && newName !== template.name) {
            onRenameTemplate?.(template.id, newName.trim())
        }
        setOpen(false)
    }

    const handleDelete = (e) => {
        e.stopPropagation()
        if (confirm(`Are you sure you want to delete the template "${template.name}"?`)) {
            onDeleteTemplate?.(template.id)
        }
        setOpen(false)
    }

    return (
        <div className="group">
            <div className="flex items-center justify-between rounded-lg px-2 py-2 text-sm hover:bg-zinc-100 dark:hover:bg-zinc-800">
                <button
                    onClick={handleUse}
                    className="flex items-center gap-2 flex-1 text-left min-w-0"
                    title={`Use template: ${template.snippet}`}
                >
                    <FileText className="h-4 w-4 text-zinc-500 shrink-0" />
                    <div className="min-w-0 flex-1">
                        <div className="truncate font-medium">{template.name}</div>
                        <div className="truncate text-xs text-zinc-500 dark:text-zinc-400">{template.snippet}</div>
                    </div>
                </button>

                <div className="flex items-center gap-1">
                    <span className="hidden group-hover:inline text-xs text-zinc-500 dark:text-zinc-400 px-1">Use</span>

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
                                    onClick={handleUse}
                                    className="w-full px-2 py-1.5 text-left text-xs hover:bg-zinc-100 dark:hover:bg-zinc-800 flex items-center gap-2 rounded-sm"
                                >
                                    <Copy className="h-3 w-3" />
                                    Use Template
                                </button>
                                <button
                                    onClick={handleEdit}
                                    className="w-full px-2 py-1.5 text-left text-xs hover:bg-zinc-100 dark:hover:bg-zinc-800 flex items-center gap-2 rounded-sm"
                                >
                                    <Edit3 className="h-3 w-3" />
                                    Edit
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
                </div>
            </div>
        </div>
    )
}
