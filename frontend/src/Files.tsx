import {
  useEffect,
  useRef,
  useState,
  type MouseEvent,
  type DragEvent,
} from "react";
import { useVirtualizer } from "@tanstack/react-virtual";
import {
  Folder,
  FileText,
  Image,
  Film,
  Music,
  FileArchive,
  Star,
  Ellipsis,
  FileWarning,
  CloudOff,
  FolderOpen,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  Empty,
  EmptyHeader,
  EmptyTitle,
  EmptyMedia,
  EmptyDescription,
} from "@/components/ui/empty";
import { api, size, date, t, useUI, type NodeItem } from "./core";
import { cn } from "./lib/utils";

export function Icon({ row }: { row: NodeItem }) {
  const [failed, bad] = useState(false);
  const Symbol =
    (
      {
        folder: Folder,
        image: Image,
        audio: Music,
        video: Film,
        archive: FileArchive,
      } as Record<string, typeof Folder>
    )[row.kind] || FileText;
  return (
    <span className={"symbol " + row.kind}>
      {row.missing ? (
        <FileWarning />
      ) : !failed && row.kind === "image" && row.size <= 25 * 1024 ** 2 ? (
        <img
          alt=""
          loading="lazy"
          src={api + "previews/" + row.id}
          onError={() => bad(true)}
        />
      ) : (
        <Symbol fill={row.blob ? "none" : "currentColor"} />
      )}
    </span>
  );
}

type Props = {
  rows: NodeItem[];
  selected: string[];
  set: (v: string[]) => void;
  open: (r: NodeItem) => void;
  menu: (r: NodeItem, e: MouseEvent) => void;
  move: (ids: string[], to: string) => void;
  more: () => void;
  hasMore: boolean;
  empty: string;
  star: (id: string) => void;
};
export function Files({
  rows,
  selected,
  set,
  open,
  menu,
  move,
  more,
  hasMore,
  empty,
  star,
}: Props) {
  const { view } = useUI();
  const box = useRef<HTMLDivElement>(null);
  const anchor = useRef(0);
  const [width, W] = useState(700);
  const grid = view === "grid";
  const columns = grid ? Math.max(1, Math.floor(width / 185)) : 1;
  const height = grid ? 188 : view === "compact" ? 40 : 60;
  const virtual = useVirtualizer({
    count: Math.ceil(rows.length / columns),
    getScrollElement: () => box.current,
    estimateSize: () => height,
    overscan: 5,
  });
  const groups = virtual.getVirtualItems();
  const last = groups.at(-1)?.index ?? 0;
  useEffect(() => {
    virtual.measure();
  }, [height, columns]);
  useEffect(() => {
    if (hasMore && (last + 2) * columns >= rows.length) more();
  }, [last, hasMore, rows.length, columns]);
  useEffect(() => {
    if (!box.current) return;
    const observer = new ResizeObserver(([e]) => W(e.contentRect.width));
    observer.observe(box.current);
    return () => observer.disconnect();
  }, []);
  function select(i: number, multi: boolean, range: boolean) {
    const id = rows[i].id;
    if (range)
      set(
        rows
          .slice(Math.min(i, anchor.current), Math.max(i, anchor.current) + 1)
          .map((r) => r.id),
      );
    else {
      anchor.current = i;
      set(
        !multi
          ? [id]
          : selected.includes(id)
            ? selected.filter((x) => x !== id)
            : [...selected, id],
      );
    }
  }
  function drop(e: DragEvent, r: NodeItem) {
    const data = e.dataTransfer.getData("application/x-teledrive");
    if (!r.blob && data) {
      e.stopPropagation();
      e.preventDefault();
      move(JSON.parse(data), r.id);
    }
  }
  return (
    <div ref={box} className={"filebox " + view}>
      {!rows.length && (
        <Empty>
          <EmptyHeader>
            <EmptyMedia>
              <FolderOpen />
            </EmptyMedia>
            <EmptyTitle>{empty}</EmptyTitle>
            <EmptyDescription>
              {t(
                "Здесь появятся подходящие файлы.",
                "Matching files will appear here.",
              )}
            </EmptyDescription>
          </EmptyHeader>
        </Empty>
      )}
      <div style={{ height: virtual.getTotalSize(), position: "relative" }}>
        {groups.map((g) => (
          <div
            key={g.index}
            className="strip"
            style={{
              transform: "translateY(" + g.start + "px)",
              height,
              gridTemplateColumns: "repeat(" + columns + ",minmax(0,1fr))",
            }}
          >
            {rows
              .slice(g.index * columns, (g.index + 1) * columns)
              .map((r, j) => {
                const i = g.index * columns + j,
                  checked = selected.includes(r.id);
                return (
                  <div
                    key={r.id}
                    className={cn("entry", checked && "chosen")}
                    tabIndex={0}
                    role="group"
                    aria-label={r.name}
                    draggable={!r.trash}
                    onDragStart={(e) =>
                      e.dataTransfer.setData(
                        "application/x-teledrive",
                        JSON.stringify(checked ? selected : [r.id]),
                      )
                    }
                    onDrop={(e) => drop(e, r)}
                    onDragOver={(e) => e.preventDefault()}
                    onContextMenu={(e) => menu(r, e)}
                    onClick={(e) =>
                      select(i, e.ctrlKey || e.metaKey, e.shiftKey)
                    }
                    onDoubleClick={() => open(r)}
                    onKeyDown={(e) => {
                      if (e.target !== e.currentTarget) return;
                      if (e.key === "Enter") open(r);
                      if (e.key === " ") {
                        e.preventDefault();
                        select(i, true, e.shiftKey);
                      }
                      const step: Record<string, number> = {
                        ArrowDown: columns,
                        ArrowUp: -columns,
                        ArrowLeft: -1,
                        ArrowRight: 1,
                      };
                      const next = i + step[e.key];
                      if (rows[next]) {
                        e.preventDefault();
                        select(next, false, e.shiftKey);
                        virtual.scrollToIndex(Math.floor(next / columns), {
                          align: "auto",
                        });
                        requestAnimationFrame(() =>
                          document.getElementById("row" + next)?.focus(),
                        );
                      }
                    }}
                    id={"row" + i}
                  >
                    <input
                      type="checkbox"
                      checked={checked}
                      aria-label={t("Выбрать ", "Select ") + r.name}
                      onChange={() => select(i, true, false)}
                      onClick={(e) => e.stopPropagation()}
                    />
                    <Icon row={r} />
                    <span className="filename truncate" title={r.name}>
                      {r.name}
                      {r.missing ? <CloudOff size={15} /> : null}
                    </span>
                    <span className="filetype truncate">
                      {r.blob
                        ? r.ext.toUpperCase() || r.mime
                        : t("Папка", "Folder")}
                    </span>
                    <span className="filesize">
                      {r.blob ? size(r.size) : "—"}
                    </span>
                    <span className="filedate">{date(r.modified)}</span>
                    <Button
                      size="icon-sm"
                      className={cn("star", !!r.favorite && "gold")}
                      variant="ghost"
                      aria-label={t("Избранное", "Favorite")}
                      disabled={!!r.trash}
                      onClick={(e) => {
                        e.stopPropagation();
                        star(r.id);
                      }}
                    >
                      <Star fill={r.favorite ? "currentColor" : "none"} />
                    </Button>
                    <Button
                      size="icon-sm"
                      className="dots"
                      variant="ghost"
                      aria-label={t("Действия", "Actions")}
                      onClick={(e) => menu(r, e)}
                    >
                      <Ellipsis />
                    </Button>
                  </div>
                );
              })}
          </div>
        ))}
      </div>
    </div>
  );
}

export async function collect(
  entries: FileSystemEntry[],
): Promise<{ file: File; path: string[] }[]> {
  const out: { file: File; path: string[] }[] = [];
  async function visit(item: FileSystemEntry) {
    if (item.isFile) {
      const file = await new Promise<File>((resolve, reject) =>
        (item as FileSystemFileEntry).file(resolve, reject),
      );
      out.push({ file, path: item.fullPath.split("/").filter(Boolean) });
    } else {
      const reader = (item as FileSystemDirectoryEntry).createReader();
      for (;;) {
        const chunk = await new Promise<FileSystemEntry[]>((resolve, reject) =>
          reader.readEntries(resolve, reject),
        );
        if (!chunk.length) break;
        for (const child of chunk) await visit(child);
      }
    }
  }
  for (const entry of entries) await visit(entry);
  return out;
}
