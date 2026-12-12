import { useEffect, useRef, useState, type MouseEvent } from "react";
import { useInfiniteQuery, useQuery } from "@tanstack/react-query";
import { toast } from "sonner";
import {
  Home,
  FolderClosed,
  Clock,
  Image,
  Film,
  Music,
  FileText,
  FileArchive,
  Star,
  Trash2,
  ArrowDownUp,
  Settings2,
  Search,
  SlidersHorizontal,
  CloudCheck,
  CloudOff,
  LoaderCircle,
  Upload,
  FolderPlus,
  LayoutGrid,
  List,
  Table2,
  ChevronRight,
  Menu,
  Download,
  Copy,
  FolderInput,
  Pencil,
  Undo2,
  Info,
  Eye,
  Bell,
  FileUp,
  FolderUp,
  Bookmark,
  RefreshCw,
  X,
  ArrowLeft,
  ArrowRight,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  Dialog,
  DialogContent,
  DialogTitle,
  DialogDescription,
} from "@/components/ui/dialog";
import { Skeleton } from "@/components/ui/skeleton";
import { Separator } from "@/components/ui/separator";
import {
  api,
  client,
  date,
  size,
  request,
  t,
  report,
  explain,
  useUI,
  params,
  type NodeItem,
  type Status,
  type Listing,
  type Job,
} from "./core";
import { Files, collect } from "./Files";
import { Destination, Jobs, Preferences, Viewer } from "./Panels";
import { Brand } from "./Wizard";
import { cn } from "./lib/utils";

type Op = {
  action: string;
  ids: string[];
  parent?: string | null;
  name?: string;
  mode?: string;
  confirm?: boolean;
};
type Saved = { id: number; name: string; size: number };
function Ad({
  ad,
}: {
  ad: { text: string; title: string; url: string; index: number };
}) {
  const ref = useRef<HTMLAnchorElement>(null);
  useEffect(() => {
    if (!ref.current) return;
    const observer = new IntersectionObserver(([entry]) => {
      if (entry.isIntersecting) {
        observer.disconnect();
        void request("ads/" + ad.index, {}).catch(report);
      }
    });
    observer.observe(ref.current);
    return () => observer.disconnect();
  }, [ad]);
  return (
    <a
      ref={ref}
      href={/^https:\/\//.test(ad.url) ? ad.url : undefined}
      rel="noreferrer"
      target="_blank"
      onClick={() =>
        request("ads/" + ad.index + "?click=true", {}).catch(report)
      }
    >
      {t("Реклама", "Sponsored")} · {ad.title} {ad.text}
    </a>
  );
}
export function Drive({ status: s }: { status: Status }) {
  const nav = [
    ["home", Home, t("Главная", "Home")],
    ["files", FolderClosed, t("Мои файлы", "My files")],
    ["recent", Clock, t("Недавние", "Recent")],
    ["image", Image, t("Изображения", "Images")],
    ["video", Film, t("Видео", "Videos")],
    ["audio", Music, t("Аудио", "Audio")],
    ["document", FileText, t("Документы", "Documents")],
    ["archive", FileArchive, t("Архивы", "Archives")],
    ["favorite", Star, t("Избранное", "Favorites")],
    ["trash", Trash2, t("Корзина", "Trash")],
    ["jobs", ArrowDownUp, t("Передачи", "Transfers")],
    ["settings", Settings2, t("Настройки", "Settings")],
  ] as const;
  const [place, route] = useState(location.hash.slice(1) || "files");
  const [section, id] = place.split("/");
  const parent = id || null;
  const [text, Q] = useState(""),
    [q, search] = useState(""),
    [filters, F] = useState<Record<string, string>>({});
  const searching = !!q || Object.values(filters).some(Boolean);
  const page = searching ? "search" : section;
  const list = !["settings", "jobs"].includes(page);
  const dest = page === "files" ? parent : null;
  const [sort, S] = useState("name"),
    [desc, D] = useState(false);
  const [selected, select] = useState<string[]>([]),
    [dialog, modal] = useState(""),
    [name, N] = useState("");
  const [menu, pop] = useState<{ x: number; y: number } | null>(null),
    [mobile, side] = useState(false);
  const [viewer, V] = useState<NodeItem>(),
    [conflict, C] = useState<Op>();
  const [jobs, J] = useState<Job[]>([]),
    [busy, B] = useState(false),
    [before, offset] = useState(0);
  const input = useRef<HTMLInputElement>(null),
    folder = useRef<HTMLInputElement>(null),
    find = useRef<HTMLInputElement>(null);
  const { view, set } = useUI();
  const active = jobs.filter(
    (j) => !["done", "cancelled", "failed"].includes(j.status),
  ).length;
  const args = params({
    section: page,
    parent: dest,
    q,
    sort,
    desc,
    kind: filters.kind,
    ext: filters.ext,
    low: filters.low ? Math.round(+filters.low * 1048576) : null,
    high: filters.high ? Math.round(+filters.high * 1048576) : null,
    since: filters.since
      ? new Date(filters.since + "T00:00:00").getTime()
      : null,
    until: filters.until
      ? new Date(filters.until + "T23:59:59.999").getTime()
      : null,
  });
  const listing = useInfiniteQuery({
    queryKey: ["nodes", args, s.head],
    enabled: list,
    initialPageParam: 0,
    queryFn: ({ pageParam }) =>
      request<Listing>("nodes?" + args + "&offset=" + pageParam),
    getNextPageParam: (last, pages) =>
      pages.length * 150 < last.total ? pages.length * 150 : undefined,
  });
  const rows = listing.data?.pages.flatMap((p) => p.items) ?? [];
  const current = rows.find((r) => r.id === selected[0]);
  const data = listing.data?.pages[0];
  const details = useQuery({
    queryKey: ["detail", current?.id],
    enabled: dialog === "info" && !!current,
    queryFn: () =>
      request<{ data: { hash: string; parts: unknown[] } | null }>(
        "nodes/" + current!.id,
      ),
  });
  const saved = useQuery({
    queryKey: ["saved", before],
    enabled: dialog === "saved",
    queryFn: () => request<Saved[]>("saved?before=" + before),
  });
  const ads = useQuery({
    queryKey: ["ads"],
    queryFn: () =>
      request<{ text: string; title: string; url: string; index: number }[]>(
        "ads",
      ),
    refetchInterval: 300000,
  });
  const reload = () => client.invalidateQueries({ queryKey: ["status"] });
  function go(p: string) {
    if (location.hash !== "#" + p) history.pushState(null, "", "#" + p);
    route(p);
    select([]);
    side(false);
    Q("");
    search("");
    F({});
    modal("");
  }
  useEffect(() => {
    const back = () => {
      route(location.hash.slice(1) || "files");
      select([]);
      Q("");
      F({});
      search("");
    };
    window.addEventListener("hashchange", back);
    const ev = new EventSource(api + "events");
    ev.onmessage = (e) => {
      const changes: Job[] = JSON.parse(e.data);
      J(changes);
      void reload();
    };
    ev.onerror = () => void reload();
    return () => {
      ev.close();
      window.removeEventListener("hashchange", back);
    };
  }, []);
  useEffect(() => {
    if (text.trim() === q) return;
    const timer = setTimeout(() => {
      search(text.trim());
      select([]);
    }, 240);
    return () => clearTimeout(timer);
  }, [text, q]);
  useEffect(() => {
    function keys(e: KeyboardEvent) {
      if (
        dialog ||
        ["INPUT", "TEXTAREA", "SELECT"].includes(
          (e.target as HTMLElement).tagName,
        )
      )
        return;
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        find.current?.focus();
      }
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "a" && list) {
        e.preventDefault();
        select(rows.map((r) => r.id));
      }
      if (e.key === "Escape") {
        select([]);
        side(false);
        pop(null);
      }
      if (e.key === "F2" && current && page !== "trash") action("rename");
      if (e.key === "Delete" && current)
        action(page === "trash" ? "purge" : "trash");
    }
    window.addEventListener("keydown", keys);
    return () => window.removeEventListener("keydown", keys);
  });
  async function edit(op: Op) {
    if (busy) return;
    B(true);
    try {
      await request("nodes", { ...op, head: s.head });
      select([]);
      modal("");
      await reload();
    } catch (e) {
      if ((e as Error).message === "Name conflict") {
        C(op);
        modal("conflict");
      } else {
        report(e);
        void reload();
      }
    } finally {
      B(false);
    }
  }
  async function upload(batch: { file: File; path: string[] }[]) {
    if (!batch.length) return;
    const target = dest;
    toast(t("Подготовка файлов", "Preparing files") + " · " + batch.length, {
      action: { label: t("Передачи", "Transfers"), onClick: () => go("jobs") },
    });
    for (const { file, path } of batch) {
      try {
        const key = await request<string>("transfers", {
          path,
          parent: target,
          size: file.size,
        });
        await request("transfers/" + key, file, "PUT");
      } catch (e) {
        report(e);
      }
    }
  }
  function download(ids: string[]) {
    void request("content", ids)
      .then(() =>
        toast.success(t("Добавлено в очередь", "Queued"), {
          action: {
            label: t("Передачи", "Transfers"),
            onClick: () => go("jobs"),
          },
        }),
      )
      .catch(report);
  }
  function open(r: NodeItem) {
    if (r.trash) {
      select([r.id]);
      modal("info");
    } else if (!r.blob) go("files/" + r.id);
    else {
      V(r);
      modal("view");
    }
  }
  function action(a: string) {
    pop(null);
    if (a === "view" && current) open(current);
    else if (a === "download") download(selected);
    else if (["trash", "favorite", "restore"].includes(a))
      void edit({ action: a, ids: selected });
    else if (a === "purge") {
      if (
        confirm(
          t(
            "Навсегда удалить выбранные объекты и их последние копии в Telegram?",
            "Permanently delete these items and their last copies in Telegram?",
          ),
        )
      )
        void edit({ action: a, ids: selected, confirm: true });
    } else {
      N(a === "rename" ? current?.name || "" : "");
      modal(a);
    }
  }
  const actions = [
    ["view", Eye, t("Открыть", "Open")],
    ["download", Download, t("Скачать", "Download")],
    ["favorite", Star, t("Изменить избранное", "Toggle favorite")],
    ["rename", Pencil, t("Переименовать", "Rename")],
    ["move", FolderInput, t("Переместить", "Move")],
    ["copy", Copy, t("Копировать", "Copy")],
    ["info", Info, t("Свойства", "Properties")],
    ["trash", Trash2, t("В корзину", "Move to trash")],
    ["restore", Undo2, t("Восстановить", "Restore")],
    ["purge", Trash2, t("Удалить навсегда", "Delete permanently")],
  ] as const;
  const available = actions.filter(
    ([a]) =>
      (selected.length === 1 || !["rename", "info", "view"].includes(a)) &&
      (a === "info" || (page === "trash") === ["purge", "restore"].includes(a)),
  );
  function menuAt(r: NodeItem, e: MouseEvent) {
    e.preventDefault();
    e.stopPropagation();
    if (!selected.includes(r.id)) select([r.id]);
    pop({
      x: Math.max(4, Math.min(innerWidth - 238, e.clientX)),
      y: Math.max(4, Math.min(innerHeight - 336, e.clientY)),
    });
  }
  const titles: Record<string, string> = {
    ...Object.fromEntries(actions.map(([a, , l]) => [a, l])),
    mkdir: t("Новая папка", "New folder"),
    upload: t("Загрузить", "Upload"),
    saved: t("Импорт из «Избранного» Telegram", "Import from Saved Messages"),
    filter: t("Фильтры", "Filters"),
    conflict: t("Имя уже занято", "Name already exists"),
    notifications: t("Уведомления", "Notifications"),
  };
  return (
    <div
      className={cn("drive", mobile && "show-side")}
      onClick={() => pop(null)}
    >
      <aside>
        <Brand />
        <nav>
          {nav.map(([key, Icon, title], i) => (
            <div key={key}>
              {[3, 8, 11].includes(i) && <Separator />}
              <button
                className={cn(page === key && "here")}
                onClick={() => go(key)}
              >
                <Icon />
                {title}
                {key === "jobs" && active > 0 && <b>{active}</b>}
              </button>
            </div>
          ))}
        </nav>
        <div className="account">
          <b>{s.user.name}</b>
          <span>
            {size(s.bytes)} ·{" "}
            {s.connected ? t("В сети", "Online") : t("Нет связи", "Offline")}
          </span>
        </div>
      </aside>
      {mobile && (
        <button
          className="scrim"
          onClick={() => side(false)}
          aria-label="Close"
        />
      )}
      <main className="workspace">
        <header>
          <Button
            className="hamburger"
            aria-label="Menu"
            variant="ghost"
            size="icon"
            onClick={() => side(true)}
          >
            <Menu />
          </Button>
          <div className="finder">
            <Search />
            <input
              placeholder={t("Поиск по диску", "Search drive")}
              ref={find}
              value={text}
              onChange={(e) => Q(e.target.value)}
            />
            {searching ? (
              <Button
                variant="ghost"
                aria-label="Clear"
                size="icon"
                onClick={() => {
                  Q("");
                  F({});
                }}
              >
                <X />
              </Button>
            ) : (
              <kbd>Ctrl K</kbd>
            )}
            <Button
              aria-label={titles.filter}
              title={titles.filter}
              size="icon"
              variant="ghost"
              onClick={() => modal("filter")}
            >
              <SlidersHorizontal />
            </Button>
          </div>
          <div className="tools">
            <Button
              aria-label="Sync"
              title={date(s.last)}
              size="icon"
              variant="ghost"
              disabled={s.syncing}
              onClick={() =>
                request("sync/pull", {}).then(reload).catch(report)
              }
            >
              {s.syncing ? (
                <LoaderCircle className="animate-spin" />
              ) : s.connected ? (
                <CloudCheck />
              ) : (
                <CloudOff />
              )}
            </Button>
            <Button
              aria-label={titles.notifications}
              variant="ghost"
              size="icon"
              onClick={() => modal("notifications")}
            >
              <Bell />
            </Button>
            <Button
              aria-label={titles.mkdir}
              title={titles.mkdir}
              variant="outline"
              onClick={() => action("mkdir")}
            >
              <FolderPlus />
              <span>{titles.mkdir}</span>
            </Button>
            <Button aria-label={titles.upload} onClick={() => modal("upload")}>
              <Upload />
              <span>{titles.upload}</span>
            </Button>
          </div>
        </header>
        {s.error && <p role="alert">{explain(s.error)}</p>}
        {ads.data?.map((ad) => (
          <Ad key={ad.index} ad={ad} />
        ))}
        <div className="subbar">
          <div className="tools crumbs">
            <Button
              aria-label="Back"
              variant="ghost"
              size="icon-sm"
              onClick={() => history.back()}
            >
              <ArrowLeft />
            </Button>
            <Button
              aria-label="Forward"
              variant="ghost"
              size="icon-sm"
              onClick={() => history.forward()}
            >
              <ArrowRight />
            </Button>
            <h1 onClick={() => go(page === "search" ? "files" : page)}>
              {searching
                ? t("Поиск", "Search")
                : nav.find(([k]) => k === page)?.[2]}
            </h1>
            {data?.path.map((r) => (
              <button key={r.id} onClick={() => go("files/" + r.id)}>
                <ChevronRight />
                {r.name}
              </button>
            ))}
          </div>
          {list && (
            <div className="tools">
              <select
                aria-label="Sort"
                value={sort}
                onChange={(e) => S(e.target.value)}
              >
                {Object.entries({
                  name: t("Имя", "Name"),
                  size: t("Размер", "Size"),
                  created: t("Создание", "Created"),
                  modified: t("Изменение", "Modified"),
                  type: t("Тип", "Type"),
                }).map(([k, v]) => (
                  <option key={k} value={k}>
                    {v}
                  </option>
                ))}
              </select>
              <Button
                size="icon-sm"
                variant="ghost"
                aria-label="Order"
                onClick={() => D(!desc)}
              >
                {desc ? "↓" : "↑"}
              </Button>
              {(["table", "grid", "compact"] as const).map((v, i) => {
                const Icon = [Table2, LayoutGrid, List][i];
                return (
                  <Button
                    size="icon-sm"
                    variant={view === v ? "secondary" : "ghost"}
                    aria-label={v}
                    key={v}
                    onClick={() => set("view", v)}
                  >
                    <Icon />
                  </Button>
                );
              })}
            </div>
          )}
        </div>

        {list ? (
          <section
            className="listing"
            onDragOver={(e) => e.preventDefault()}
            onDrop={(e) => {
              e.preventDefault();
              const items = Array.from(e.dataTransfer.items)
                .map((i) => i.webkitGetAsEntry?.())
                .filter(Boolean) as FileSystemEntry[];
              if (items.length) collect(items).then(upload).catch(report);
              else
                void upload(
                  Array.from(e.dataTransfer.files).map((file) => ({
                    file,
                    path: [file.name],
                  })),
                );
            }}
          >
            {selected.length > 0 ? (
              <div className="tools selection">
                <Button
                  size="icon-sm"
                  aria-label="Clear"
                  variant="ghost"
                  onClick={() => select([])}
                >
                  <X />
                </Button>
                {selected.length}
                {available.map(([k, Icon, title]) => (
                  <Button
                    variant="ghost"
                    size="icon-sm"
                    key={k}
                    title={title}
                    aria-label={title}
                    onClick={() => action(k)}
                  >
                    <Icon />
                  </Button>
                ))}
              </div>
            ) : (
              <div className="labels">
                <input
                  type="checkbox"
                  aria-label="Select all"
                  checked={false}
                  onChange={() => select(rows.map((r) => r.id))}
                />
                <span>
                  {t("Имя", "Name")} · {data?.total ?? 0}
                </span>
                <span className="filetype">{t("Тип", "Type")}</span>
                <span className="filesize">{t("Размер", "Size")}</span>
                <span className="filedate">{t("Изменено", "Modified")}</span>
              </div>
            )}
            {listing.error ? (
              <p role="alert">
                {explain(listing.error.message)}{" "}
                <button onClick={() => listing.refetch()}>
                  <RefreshCw />
                </button>
              </p>
            ) : listing.isPending ? (
              <Skeleton className="h-20" />
            ) : (
              <Files
                key={args}
                rows={rows}
                selected={selected}
                set={select}
                menu={menuAt}
                open={open}
                move={(ids, parent) =>
                  void edit({ ids, parent, action: "move" })
                }
                hasMore={listing.hasNextPage && !listing.isFetching}
                more={() => void listing.fetchNextPage()}
                star={(id) => void edit({ action: "favorite", ids: [id] })}
                empty={
                  searching
                    ? t("Ничего не найдено", "No matches")
                    : t("Здесь пока пусто", "Nothing here yet")
                }
              />
            )}
          </section>
        ) : page === "jobs" ? (
          <Jobs jobs={jobs} />
        ) : (
          <Preferences s={s} />
        )}
      </main>
      {menu && (
        <div className="popup" style={{ left: menu.x, top: menu.y }}>
          {available.map(([k, Icon, title]) => (
            <Button key={k} variant="ghost" onClick={() => action(k)}>
              <Icon />
              {title}
            </Button>
          ))}
        </div>
      )}
      {[input, folder].map((ref, i) => (
        <input
          type="file"
          key={i}
          hidden
          multiple
          ref={ref}
          {...(i ? { webkitdirectory: "" } : {})}
          onChange={(e) => {
            const batch = Array.from(e.target.files ?? []).map((file) => ({
              file,
              path: (file.webkitRelativePath || file.name).split("/"),
            }));
            void upload(batch);
            e.target.value = "";
          }}
        />
      ))}
      <Dialog open={!!dialog} onOpenChange={(v) => !v && modal("")}>
        <DialogContent className={dialog === "view" ? "wide" : ""}>
          <DialogTitle className="truncate">
            {dialog === "view" ? viewer?.name : titles[dialog]}
          </DialogTitle>
          <DialogDescription className="sr-only">TeleDrive</DialogDescription>
          {["mkdir", "rename"].includes(dialog) && (
            <form
              className="choices"
              onSubmit={(e) => {
                e.preventDefault();
                void edit({
                  action: dialog,
                  name,
                  ids: selected,
                  parent: dest,
                });
              }}
            >
              <Input
                autoFocus
                required
                aria-label="Name"
                value={name}
                onChange={(e) => N(e.target.value)}
              />
              <Button disabled={busy}>{t("Сохранить", "Save")}</Button>
            </form>
          )}
          {dialog === "upload" && (
            <div className="choices">
              <Button
                variant="outline"
                onClick={() => {
                  modal("");
                  input.current?.click();
                }}
              >
                <FileUp />
                {t("Выбрать файлы", "Choose files")}
              </Button>
              <Button
                variant="outline"
                onClick={() => {
                  modal("");
                  folder.current?.click();
                }}
              >
                <FolderUp />
                {t("Выбрать папку", "Choose folder")}
              </Button>
              <Button
                variant="outline"
                onClick={() => {
                  offset(0);
                  modal("saved");
                }}
              >
                <Bookmark />
                {titles.saved}
              </Button>
              <p>
                {t(
                  "При совпадении имён сохраняются обе копии.",
                  "Both copies are kept when names match.",
                )}
              </p>
            </div>
          )}
          {dialog === "saved" && (
            <div className="choices">
              {saved.error?.message}
              {saved.isLoading
                ? "…"
                : !saved.data?.length
                  ? t("Документы не найдены", "No documents")
                  : null}
              {saved.data?.map((m) => (
                <Button
                  variant="outline"
                  key={m.id}
                  onClick={() =>
                    request("transfers", {
                      parent: dest,
                      path: [m.name],
                      saved: m.id,
                      size: m.size,
                    })
                      .then(() => go("jobs"))
                      .catch(report)
                  }
                >
                  <Download />
                  <span className="truncate">{m.name}</span>
                  {size(m.size)}
                </Button>
              ))}
              {saved.data?.length === 50 && (
                <Button onClick={() => offset(saved.data!.at(-1)!.id)}>
                  {t("Далее", "Next")}
                </Button>
              )}
            </div>
          )}
          {dialog === "conflict" && conflict && (
            <div className="choices">
              {Object.entries({
                keep: t("Сохранить оба", "Keep both"),
                replace: t("Заменить через корзину", "Replace via trash"),
                skip: t("Пропустить", "Skip"),
              }).map(([mode, title]) => (
                <Button
                  key={mode}
                  variant="outline"
                  onClick={() => edit({ ...conflict, mode })}
                >
                  {title}
                </Button>
              ))}
            </div>
          )}
          {["copy", "move"].includes(dialog) && (
            <Destination
              onPick={(parent) =>
                edit({ action: dialog, ids: selected, parent })
              }
            />
          )}
          {dialog === "info" && current && (
            <div className="choices">
              <b>{current.name}</b>
              <p>
                {current.original} · {size(current.size)} · {current.mime}
              </p>
              <p>
                {t("Создано", "Created")} {date(current.created)}
              </p>
              <p>
                {t("Изменено", "Modified")} {date(current.modified)}
              </p>
              {details.data?.data && (
                <p>
                  SHA-256 · {details.data.data.hash}
                  <br />
                  {t("Частей", "Parts")} · {details.data.data.parts.length}
                </p>
              )}
            </div>
          )}
          {dialog === "view" && viewer && (
            <Viewer
              key={viewer.id}
              row={viewer}
              download={() => download([viewer.id])}
              next={(dir) => {
                const files = rows.filter((r) => r.blob);
                V(
                  files[
                    (files.findIndex((r) => r.id === viewer.id) +
                      files.length +
                      dir) %
                      files.length
                  ],
                );
              }}
            />
          )}
          {dialog === "notifications" && (
            <div className="choices">
              <p>{explain(s.error) || date(s.last)}</p>
              {jobs.slice(0, 10).map((j) => (
                <button key={j.id} onClick={() => go("jobs")}>
                  {j.name} ·{" "}
                  {explain(j.error) || size(j.done) + " / " + size(j.size)}
                </button>
              ))}
            </div>
          )}
          {dialog === "filter" && (
            <div className="choices">
              <select
                value={filters.kind || ""}
                onChange={(e) => F({ ...filters, kind: e.target.value })}
              >
                <option value="">{t("Все типы", "All types")}</option>
                {nav.slice(3, 8).map(([k, , title]) => (
                  <option key={k} value={k}>
                    {title}
                  </option>
                ))}
              </select>
              {Object.entries({
                ext: t("Расширение", "Extension"),
                low: t("От, МиБ", "Min MiB"),
                high: t("До, МиБ", "Max MiB"),
                since: t("Изменено с", "Modified from"),
                until: t("Изменено по", "Modified until"),
              }).map(([k, title]) => (
                <label key={k}>
                  {title}
                  <Input
                    type={
                      k === "ext"
                        ? "text"
                        : ["low", "high"].includes(k)
                          ? "number"
                          : "date"
                    }
                    min="0"
                    value={filters[k] || ""}
                    onChange={(e) => {
                      select([]);
                      F({ ...filters, [k]: e.target.value });
                    }}
                  />
                </label>
              ))}
              <Button onClick={() => modal("")}>
                {t("Показать", "Show")} · {data?.total}
              </Button>
            </div>
          )}
        </DialogContent>
      </Dialog>
    </div>
  );
}
