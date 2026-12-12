import { useEffect, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  ChevronLeft,
  ChevronRight,
  Download,
  Maximize2,
  ZoomIn,
  ZoomOut,
  Folder,
  CloudDownload,
  CloudUpload,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Progress } from "@/components/ui/progress";
import { toast } from "sonner";
import {
  api,
  size,
  date,
  t,
  explain,
  useUI,
  request,
  refresh,
  report,
  params,
  type Listing,
  type Status,
  type NodeItem,
  type Job,
} from "./core";

function PDF({ url }: { url: string }) {
  const ref = useRef<HTMLCanvasElement>(null);
  const [page, P] = useState(1),
    [pages, N] = useState(0);
  const doc = useQuery({
    queryKey: ["pdf", url],
    gcTime: 0,
    queryFn: async () => {
      const pdf = await import("pdfjs-dist");
      pdf.GlobalWorkerOptions.workerSrc = (
        await import("pdfjs-dist/build/pdf.worker.min.mjs?url")
      ).default;
      return pdf.getDocument({ url, isEvalSupported: false } as Parameters<
        typeof pdf.getDocument
      >[0]).promise;
    },
  });
  useEffect(() => {
    if (!doc.data) return;
    const pdf = doc.data;
    N(pdf.numPages);
    let stop = false,
      cancel: undefined | (() => void);
    pdf
      .getPage(page)
      .then((p) => {
        if (stop || !ref.current) return;
        const view = p.getViewport({ scale: 1.35 });
        const canvas = ref.current;
        canvas.width = view.width;
        canvas.height = view.height;
        const task = p.render({ canvas, viewport: view });
        cancel = () => task.cancel();
        task.promise.catch((e) => {
          if (!stop) report(e);
        });
      })
      .catch(report);
    return () => {
      stop = true;
      cancel?.();
    };
  }, [doc.data, page]);
  useEffect(
    () => () => {
      void doc.data?.cleanup();
    },
    [doc.data],
  );
  return (
    <div>
      {doc.error?.message}
      <div className="tools centered">
        <Button disabled={page <= 1} onClick={() => P(page - 1)}>
          <ChevronLeft />
        </Button>
        {page} / {pages}
        <Button disabled={page >= pages} onClick={() => P(page + 1)}>
          <ChevronRight />
        </Button>
      </div>
      <canvas ref={ref} />
    </div>
  );
}

export function Viewer({
  row,
  next,
  download,
}: {
  row: NodeItem;
  next: (dir: number) => void;
  download: () => void;
}) {
  const [scale, zoom] = useState(1),
    [failed, bad] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  const url = api + "content/" + row.id;
  const image = ["jpg", "jpeg", "png", "gif", "webp"].includes(row.ext);
  const text = ["txt", "md", "markdown", "json", "csv"].includes(row.ext);
  const sample = useQuery({
    queryKey: ["text", row.id],
    enabled: text,
    queryFn: async () => {
      if (!row.size) return "";
      const res = await fetch(url, { headers: { Range: "bytes=0-1048575" } });
      if (!res.ok) throw Error("Read failed");
      return res.text();
    },
  });
  const props = { src: url, onError: () => bad(true) };
  const unsupported = (
    <p>
      {row.mime} · {size(row.size)} ·{" "}
      {t("Предпросмотр недоступен", "Preview unavailable")}
    </p>
  );
  return (
    <div ref={ref} className="viewer">
      <div className="stage">
        {failed ? (
          unsupported
        ) : image ? (
          <img
            alt={row.name}
            {...props}
            style={{ width: scale * 100 + "%", maxWidth: "none" }}
          />
        ) : ["mp4", "webm"].includes(row.ext) ? (
          <video {...props} controls />
        ) : ["mp3", "wav"].includes(row.ext) ? (
          <audio controls {...props} />
        ) : row.ext === "pdf" ? (
          <PDF url={url} />
        ) : text ? (
          <pre>
            {sample.error?.message || sample.data}
            {row.size > 1048576 ? "…" : ""}
          </pre>
        ) : (
          unsupported
        )}
      </div>
      <div className="tools centered">
        <Button
          aria-label="Previous"
          variant="outline"
          onClick={() => next(-1)}
        >
          <ChevronLeft />
        </Button>
        {image && (
          <>
            <Button
              aria-label="−"
              variant="ghost"
              onClick={() => zoom(Math.max(0.25, scale - 0.25))}
            >
              <ZoomOut />
            </Button>
            <Button
              aria-label="+"
              variant="ghost"
              onClick={() => zoom(Math.min(5, scale + 0.25))}
            >
              <ZoomIn />
            </Button>
          </>
        )}
        <Button
          aria-label="Fullscreen"
          variant="ghost"
          onClick={() =>
            void (document.fullscreenElement
              ? document.exitFullscreen()
              : ref.current?.requestFullscreen())
          }
        >
          <Maximize2 />
        </Button>
        <Button onClick={download}>
          <Download />
          {t("Скачать", "Download")}
        </Button>
        <Button aria-label="Next" variant="outline" onClick={() => next(1)}>
          <ChevronRight />
        </Button>
      </div>
    </div>
  );
}

export function Destination({
  onPick,
}: {
  onPick: (id: string | null) => void;
}) {
  const [parent, go] = useState<string | null>(null),
    [offset, O] = useState(0);
  const { data, error } = useQuery({
    queryKey: ["dest", parent, offset],
    queryFn: () =>
      request<Listing>("nodes?" + params({ parent, kind: "folder", offset })),
  });
  return (
    <>
      <div className="tools">
        <button
          onClick={() => {
            go(null);
            O(0);
          }}
        >
          {t("Мои файлы", "My files")}
        </button>
        {data?.path.map((r) => (
          <button
            key={r.id}
            onClick={() => {
              go(r.id);
              O(0);
            }}
          >
            / {r.name}
          </button>
        ))}
      </div>
      <div className="choices">
        {error?.message}
        {data?.items.map((r) => (
          <Button
            variant="ghost"
            key={r.id}
            onClick={() => {
              go(r.id);
              O(0);
            }}
          >
            <Folder />
            {r.name}
          </Button>
        ))}
      </div>
      <div className="tools">
        {offset > 0 && (
          <Button onClick={() => O(offset - 150)}>
            <ChevronLeft />
          </Button>
        )}
        {data && offset + 150 < data.total && (
          <Button onClick={() => O(offset + 150)}>
            <ChevronRight />
          </Button>
        )}
      </div>
      <Button onClick={() => onPick(parent)}>
        {t("Выбрать эту папку", "Use this folder")}
      </Button>
    </>
  );
}

export function Jobs({ jobs }: { jobs: Job[] }) {
  const states: Record<string, string> = {
    receiving: "Подготовка",
    queued: "В очереди",
    running: "Передача",
    waiting: "Ожидание",
    committing: "Запись каталога",
    done: "Готово",
    failed: "Ошибка",
    cancelled: "Отменено",
  };
  return (
    <div className="pane">
      {!jobs.length && <p>{t("Передач пока нет", "No transfers yet")}</p>}
      {jobs.map((j) => {
        const percent = j.size
          ? Math.min(100, Math.floor((j.done / j.size) * 100))
          : j.status === "done"
            ? 100
            : 0;
        const action = (a: string) =>
          request("transfers/" + j.id + "/" + a, {}).catch(report);
        return (
          <article key={j.id}>
            <div className="tools">
              {["upload", "import"].includes(j.kind) ? (
                <CloudUpload />
              ) : (
                <CloudDownload />
              )}
              <strong className="truncate">{j.name}</strong>
              <span>
                {t(states[j.status], j.status)} · {percent}%
              </span>
            </div>
            <Progress value={percent} />
            <p>
              {size(j.done)} / {size(j.size)}{" "}
              {j.speed > 0
                ? " · " +
                  size(j.speed) +
                  "/s · ~" +
                  Math.ceil((j.size - j.done) / j.speed) +
                  " s"
                : ""}{" "}
              {explain(j.error)} {j.target}
            </p>
            <div className="tools">
              {j.error === "Select file again" ? (
                <label>
                  {t("Выберите исходный файл", "Select the original file")}
                  <Input
                    type="file"
                    onChange={async (e) => {
                      const file = e.target.files?.[0];
                      if (!file) return;
                      if (file.size !== j.size || file.name !== j.name) {
                        report(Error("Source changed"));
                        return;
                      }
                      try {
                        await request("transfers/" + j.id + "/reselect", {});
                        await request("transfers/" + j.id, file, "PUT");
                      } catch (err) {
                        report(err);
                      }
                    }}
                  />
                </label>
              ) : (
                ["failed", "cancelled"].includes(j.status) && (
                  <Button size="sm" onClick={() => action("retry")}>
                    {t("Повторить", "Retry")}
                  </Button>
                )
              )}
              {j.status !== "committing" &&
                (["done", "failed", "cancelled"].includes(j.status) ? (
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => action("clear")}
                  >
                    {t("Убрать из списка", "Dismiss")}
                  </Button>
                ) : (
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => action("cancel")}
                  >
                    {t("Отменить", "Cancel")}
                  </Button>
                ))}
            </div>
          </article>
        );
      })}
    </div>
  );
}

export function Preferences({ s }: { s: Status }) {
  const ui = useUI();
  const [settings, S] = useState(s.settings);
  const [pending, P] = useState(false);
  const importRef = useRef<HTMLInputElement>(null);
  async function run(url: string, data: unknown = {}) {
    P(true);
    try {
      const value = await request(url, data);
      if (url === "auth/logout") {
        location.replace("/");
        return;
      }
      toast.success(
        typeof value === "number"
          ? t("Недоступных файлов — ", "Unavailable files — ") + value
          : t("Готово", "Done"),
      );
      void refresh();
    } catch (e) {
      report(e);
    } finally {
      P(false);
    }
  }
  return (
    <div className="pane settings">
      <article>
        <h3>{t("Аккаунт Telegram", "Telegram account")}</h3>
        <span>
          {s.user.name} · {s.user.id}
        </span>
        <p>{s.storage.map((c) => c.name + " (" + c.id + ")").join(" / ")}</p>
        <Button
          variant="outline"
          disabled={pending}
          onClick={() =>
            confirm(
              t(
                "Выйти из Telegram на этом компьютере?",
                "Sign out on this computer?",
              ),
            ) && void run("auth/logout")
          }
        >
          {t("Выйти", "Sign out")}
        </Button>
      </article>
      <article>
        <h3>{t("Внешний вид и язык", "Appearance and language")}</h3>
        <div className="tools">
          <select
            aria-label="Theme"
            value={ui.theme}
            onChange={(e) => ui.set("theme", e.target.value)}
          >
            <option value="system">{t("Системная", "System")}</option>
            <option value="light">{t("Светлая", "Light")}</option>
            <option value="dark">{t("Тёмная", "Dark")}</option>
          </select>
          <select
            aria-label="Language"
            value={ui.lang}
            onChange={(e) => ui.set("lang", e.target.value)}
          >
            <option value="ru">Русский</option>
            <option value="en">English</option>
          </select>
        </div>
      </article>
      <article>
        <h3>{t("Передачи и кэш", "Transfers and cache")}</h3>
        <p>{settings.downloads}</p>
        <Button
          variant="outline"
          onClick={() =>
            request<string>("settings/folder", {})
              .then((downloads) => downloads && S({ ...settings, downloads }))
              .catch(report)
          }
        >
          {t("Папка скачивания", "Download folder")}
        </Button>
        <FieldGroup>
          {(["parallel", "cache", "interval"] as const).map((k, i) => (
            <Field key={k}>
              <FieldLabel htmlFor={k}>
                {
                  [
                    t(
                      "Одновременные передачи (1–4)",
                      "Concurrent transfers (1–4)",
                    ),
                    t("Кэш миниатюр, МиБ", "Thumbnail cache, MiB"),
                    t(
                      "Интервал синхронизации, с (60–86400)",
                      "Sync interval, s (60–86400)",
                    ),
                  ][i]
                }
              </FieldLabel>
              <Input
                type="number"
                id={k}
                value={settings[k]}
                onChange={(e) => S({ ...settings, [k]: +e.target.value })}
              />
            </Field>
          ))}
        </FieldGroup>
        <div className="tools">
          <Button disabled={pending} onClick={() => run("settings", settings)}>
            {t("Сохранить", "Save")}
          </Button>
          <Button variant="outline" onClick={() => run("settings/cache")}>
            {t("Очистить кэш", "Clear cache")}
          </Button>
        </div>
      </article>
      <article>
        <h3>{t("Синхронизация и резервные копии", "Sync and backup")}</h3>
        <p>
          {date(s.last)} · {t("Недоступно", "Missing")} {s.missing} ·{" "}
          {t("Ожидает удаления", "Pending deletion")} {s.pending}
        </p>
        <div className="tools">
          {Object.entries({
            pull: t("Обновить", "Sync"),
            backup: t("Создать снимок", "Snapshot"),
            restore: t("Восстановить из Telegram", "Rebuild from Telegram"),
            check: t("Проверить наличие", "Check availability"),
            deep: t("Проверить SHA-256", "Verify SHA-256"),
            cleanup: t("Завершить удаление", "Finish deletion"),
          }).map(([key, title]) => (
            <Button
              variant="outline"
              disabled={pending || (key === "cleanup" && !s.pending)}
              key={key}
              onClick={() => {
                if (
                  ["cleanup", "restore", "deep"].includes(key) &&
                  !confirm(
                    title +
                      "? " +
                      (key === "deep"
                        ? t(
                            "Будут прочитаны все файлы.",
                            "This reads every file.",
                          )
                        : ""),
                  )
                )
                  return;
                void run("sync/" + key);
              }}
            >
              {title}
            </Button>
          ))}
        </div>
        <div className="tools">
          <a href={api + "export"} download>
            {t("Экспорт каталога", "Export catalog")}
          </a>
          <Button variant="ghost" onClick={() => importRef.current?.click()}>
            {t("Импорт в отдельную папку", "Import as folder")}
          </Button>
          <input
            hidden
            ref={importRef}
            type="file"
            accept=".json"
            onChange={async (e) => {
              const file = e.target.files?.[0];
              if (file)
                try {
                  await run("import", {
                    head: s.head,
                    catalog: JSON.parse(await file.text()),
                  });
                } catch (err) {
                  report(err);
                }
            }}
          />
        </div>
      </article>
      <article>
        <h3>{t("Безопасность и диагностика", "Security and diagnostics")}</h3>
        <p>
          TeleDrive 0.1.0 · Windows DPAPI · {s.connected ? "Online" : "Offline"}
        </p>
        <p>
          {t(
            "Файлы и каталог в Telegram не имеют сквозного шифрования. Экспорт содержит имена файлов и папок.",
            "Cloud files and catalog are not end-to-end encrypted. Export includes file and folder names.",
          )}
        </p>
        <p>{explain(s.error)}</p>
      </article>
    </div>
  );
}
