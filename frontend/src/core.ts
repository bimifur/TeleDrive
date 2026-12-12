import { create } from "zustand";
import { QueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
export type NodeItem = {
  id: string;
  name: string;
  parent: string | null;
  original: string;
  blob: string | null;
  kind: string;
  mime: string;
  ext: string;
  size: number;
  favorite: number;
  trash: number;
  modified: number;
  created: number;
  missing: number;
};
export type Listing = { items: NodeItem[]; path: NodeItem[]; total: number };
export type Job = {
  id: string;
  name: string;
  kind: string;
  size: number;
  done: number;
  status: string;
  error: string;
  speed: number;
  target?: string;
};
export type Channel = { id: number; name: string };
export type Settings = {
  downloads: string;
  interval: number;
  parallel: number;
  cache: number;
};
export type Status = {
  stage: string;
  connected: boolean;
  head: string;
  last: number;
  syncing: boolean;
  settings: Settings;
  user: Channel;
  storage: Channel[];
  bytes: number;
  error: string;
  missing: number;
  pending: number;
};
export const client = new QueryClient({
  defaultOptions: { queries: { retry: false, refetchOnWindowFocus: false } },
});
export const api = "/api/v1/";
export async function request<T = void>(
  path: string,
  data?: unknown,
  method?: string,
): Promise<T> {
  const raw = data instanceof Blob;
  const r = await fetch(api + path, {
    method: method ?? (data === undefined ? "GET" : "POST"),
    headers: {
      "X-TeleDrive": "1",
      ...(!raw && data !== undefined
        ? { "Content-Type": "application/json" }
        : {}),
    },
    body: raw ? data : JSON.stringify(data),
  });
  if (!r.ok)
    throw Error(
      (await r.json().catch(() => ({}))).error ??
        (r.status === 401 ? "Locked" : "Connection failed"),
    );
  return r.json();
}
export function size(n: number) {
  const i = n ? Math.min(5, Math.floor(Math.log(n) / Math.log(1024))) : 0;
  return (
    +(n / 1024 ** i).toFixed(i ? 1 : 0) +
    " " +
    ["B", "KiB", "MiB", "GiB", "TiB", "PiB"][i]
  );
}
export const useUI = create<{
  lang: string;
  theme: string;
  view: string;
  set: (k: "lang" | "theme" | "view", v: string) => void;
}>((set) => ({
  lang: localStorage.lang || "ru",
  theme: localStorage.theme || "system",
  view: localStorage.view || "table",
  set: (k, v) => {
    localStorage[k] = v;
    set({ [k]: v });
  },
}));
export function t(ru: string, en: string) {
  return useUI.getState().lang === "ru" ? ru : en;
}
export function date(n: number) {
  return new Date(n).toLocaleString(useUI.getState().lang, {
    dateStyle: "medium",
    timeStyle: "short",
  });
}
const errors: Record<string, string> = {
  Locked:
    "Откройте приложение через start.bat, чтобы получить новый одноразовый вход.",
  "Connection failed":
    "Не удалось связаться с приложением. Проверьте, запущен ли start.bat.",
  "Failed to fetch": "Прервано соединение с локальным приложением.",
  "Invalid data": "Проверьте введённые данные.",
  "Invalid name": "Укажите допустимое для Windows имя.",
  "Wrong storage":
    "Выбранные каналы не составляют пару. Проверьте каналы файлов и каталога.",
  Busy: "Приложение ещё подключается. Подождите несколько секунд.",
  "Not found": "Объект не найден.",
  "Not connected": "Хранилище не подключено.",
  "Incomplete upload": "Не удалось принять файл целиком. Выберите его заново.",
  "Incomplete download": "Файл загружен частично. Повторите скачивание.",
  "Wrong state": "Операция недоступна в текущем состоянии.",
  "Invalid catalog": "Не удалось проверить версию или целостность каталога.",
  "Logout failed":
    "Telegram не подтвердил выход. Проверьте подключение и повторите.",
  "Missing metadata":
    "Журнал каталога недоступен. Проверьте выбор каналов и восстановите каталог.",
  "No valid snapshot": "Не найден целый снимок каталога.",
  "Invalid folder": "Недопустимая папка назначения.",
  "Name conflict": "Это имя занято. Выберите другое имя.",
  "Folder exists": "Нельзя заменить папку файлом.",
  "Session revoked": "Сессия отозвана. Войдите заново.",
  "Sync conflict":
    "Обнаружены параллельные изменения. Запись приостановлена. Проверьте каталог на другом ПК.",
  "Catalog changed": "Каталог изменился. Обновите список и повторите действие.",
  "Channel unavailable": "Канал недоступен.",
  "Different channels required": "Выберите разные каналы.",
  "Channel must be private, solo and without auto-delete":
    "Нужен личный приватный канал без других участников и автоудаления.",
  "Transfers active": "Дождитесь завершения активных передач.",
  "Select file again": "Выберите исходный файл заново.",
  "Source changed":
    "Имя, размер или контрольная сумма исходного файла изменились.",
  "Checksum mismatch": "Контрольная сумма не совпадает.",
  "Missing document": "Документ недоступен в Telegram.",
  "Network or disk error": "Проверьте соединение и свободное место на диске.",
  "Invalid credentials": "Проверьте API ID, API Hash и номер телефона.",
  PhoneCodeInvalidError: "Неверный код. Попробуйте ещё раз.",
  PhoneCodeExpiredError: "Код устарел. Запросите новый.",
  PhoneNumberInvalidError: "Проверьте номер с кодом страны.",
  ApiIdInvalidError: "Telegram отклонил API ID или API Hash.",
  PasswordHashInvalidError: "Неверный облачный пароль.",
};
export function explain(s: string) {
  return t(errors[s] ?? s.replace("FloodWait ", "Повторите через (сек.) "), s);
}
export function report(e: unknown) {
  toast.error(explain(e instanceof Error ? e.message : String(e)));
}
export function refresh() {
  return client.invalidateQueries();
}
export function params(
  obj: Record<string, string | number | boolean | null | undefined>,
) {
  return new URLSearchParams(
    Object.entries(obj)
      .filter(([, v]) => v !== null && v !== undefined && v !== "")
      .map(([k, v]) => [k, String(v)]),
  ).toString();
}
