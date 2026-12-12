import { useState, type FormEvent } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  ArrowRight,
  ArrowUpRight,
  Check,
  LockKeyhole,
  Globe2,
  Eye,
  EyeOff,
  LoaderCircle,
  ShieldCheck,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Field, FieldGroup, FieldLabel } from "@/components/ui/field";
import {
  client,
  explain,
  request,
  t,
  useUI,
  type Status,
  type Channel,
} from "./core";

export function Brand() {
  return (
    <div className="brand">
      <img src="/mark.svg" alt="" />
      TeleDrive
    </div>
  );
}
function Artwork() {
  return (
    <svg className="art" viewBox="0 0 520 352" aria-hidden="true">
      <defs>
        <linearGradient id="back" x2="0.7" y2="1">
          <stop stopColor="#629dff" />
          <stop offset="1" stopColor="#1843c2" />
        </linearGradient>
        <linearGradient id="front" x2=".15" y2="1">
          <stop stopColor="#77baff" />
          <stop offset="1" stopColor="#3464f2" />
        </linearGradient>
        <linearGradient id="sheet" x2="0" y2="1">
          <stop stopColor="white" />
          <stop offset="1" stopColor="#c3e1ff" />
        </linearGradient>
        <filter id="shade" x="-60%" width="220%" y="-70%" height="250%">
          <feGaussianBlur stdDeviation="13" />
        </filter>
      </defs>
      <ellipse
        cx="261"
        cy="298"
        rx="134"
        ry="15"
        fill="#537fdb"
        opacity=".23"
        filter="url(#shade)"
      />
      <g fill="none" stroke="#8ab6f8" strokeDasharray="5 6" strokeWidth="1.6">
        <path d="M37 213Q96 218 123 135T282 94T465 136" />
        <path d="M116 290Q92 230 220 213T473 231" />
      </g>
      <g transform="rotate(-8,254,182)">
        <path
          d="M133 120Q133 104 149 104H209L229 124H354Q370 124 370 140V260Q370 277 354 277H149Q133 277 133 260Z"
          fill="url(#back)"
        />
        <g transform="rotate(-9 229 144)">
          <rect
            x="163"
            y="71"
            width="147"
            height="173"
            rx="12"
            fill="url(#sheet)"
            stroke="#b0cef8"
          />
          <rect x="180" y="90" width="113" height="76" rx="6" fill="#cde3ff" />
          <circle cx="264" cy="110" r="10" fill="#ffb965" />
          <path
            d="M180 144L214 110L262 166H186Q180 166 180 160"
            fill="#6ba6fc"
          />
          <path
            d="M212 166L258 128L293 155V160Q293 166 287 166"
            fill="#4579ef"
          />
        </g>
        <g transform="rotate(18 304 157)">
          <rect
            x="246"
            y="63"
            width="121"
            height="160"
            fill="url(#sheet)"
            rx="12"
            stroke="#bad5fa"
          />
          <path
            stroke="#aac9ff"
            strokeLinecap="round"
            strokeWidth="7"
            d="M265 93h52M265 111h82M265 129h73M265 147h82"
          />
        </g>
        <path
          d="M135 260L157 159Q160 146 174 146H381Q396 146 392 163L370 263Q367 278 351 278H151Q132 278 135 260"
          fill="url(#front)"
          stroke="#89c5ff"
          strokeWidth="2"
        />
        <path
          d="M146 264L168 164Q169 156 180 156H381"
          fill="none"
          stroke="white"
          opacity=".28"
          strokeWidth="2"
        />
        <path
          fill="white"
          d="M242 232a17 17 0 1 1 3-34 25 25 0 0 1 48 4 15 15 0 1 1-1 30Z"
          opacity=".96"
        />
      </g>
      <g fill="#4a86ff">
        <path d="M97 86q2 13 14 15-12 2-14 15-2-13-14-15 12-2 14-15M426 174q2 10 11 12-9 2-11 12-2-10-11-12 9-2 11-12" />
        <circle cx="409" cy="71" r="4" />
        <circle cx="76" cy="252" r="4" />
      </g>
    </svg>
  );
}

export function Wizard({ status, error }: { status?: Status; error: string }) {
  const { lang, set } = useUI();
  const [busy, working] = useState(false),
    [err, fail] = useState(""),
    [visible, show] = useState(false);
  const stage = status?.stage ?? "starting";
  const [files, F] = useState(0),
    [meta, M] = useState(0);
  const index =
    stage === "storage" ? 2 : ["code", "password"].includes(stage) ? 1 : 0;
  const channels = useQuery({
    queryKey: ["channels"],
    queryFn: () => request<Channel[]>("storage"),
    enabled: index === 2,
  });
  async function send(url: string, data: unknown) {
    working(true);
    fail("");
    try {
      const s = await request<Status>(url, data);
      client.setQueryData(["status"], s);
    } catch (e) {
      fail(explain((e as Error).message));
    } finally {
      working(false);
    }
  }
  function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const p = Object.fromEntries(new FormData(e.currentTarget));
    if (index === 2) {
      if (
        confirm(
          t(
            "Подключить выбранные каналы и создать недостающие?",
            "Connect selected channels and create missing ones?",
          ),
        )
      )
        void send("storage", {
          files,
          metadata: meta,
          confirm: true,
          initialize: !!p.init,
        });
    } else void send("auth/" + stage, p);
  }
  const titles: Record<string, string> = {
    starting: t("Подключение", "Connecting"),
    credentials: t("Подключите Telegram", "Connect Telegram"),
    code: t("Введите код", "Enter the code"),
    password: t("Облачный пароль", "Cloud password"),
    storage: t("Настройте хранилище", "Set up your drive"),
  };
  const notes: Record<string, string> = {
    credentials: t(
      "Укажите данные вашего приложения Telegram API и номер телефона для входа.",
      "Enter your Telegram API application credentials and phone number.",
    ),
    code: t(
      "Проверьте сообщения от Telegram на устройстве, где вы уже вошли.",
      "Check Telegram on a device where you are signed in.",
    ),
    password: t(
      "Для этого аккаунта включена двухэтапная аутентификация.",
      "This account uses two-step verification.",
    ),
    storage: t(
      "Для восстановления выберите прежнюю пару каналов. Для нового диска оставьте создание обоих каналов.",
      "Select your previous pair to recover a drive. Leave both on Create for a new drive.",
    ),
  };
  function choose(
    label: string,
    value: number,
    setValue: (v: number) => void,
    title: string,
  ) {
    return (
      <Field>
        <FieldLabel>{label}</FieldLabel>
        <select
          aria-label={label}
          value={value}
          onChange={(e) => setValue(+e.target.value)}
        >
          <option value="0">
            {t("Создать", "Create")} {title}
          </option>
          {channels.data?.map((c) => (
            <option key={c.id} value={c.id}>
              {c.name} · {c.id}
            </option>
          ))}
        </select>
      </Field>
    );
  }
  return (
    <main className="setup">
      <div className="welcome">
        <Brand />
        <div className="scene">
          <Artwork />
          <h2>{t("Ваши файлы в Telegram", "Your files in Telegram")}</h2>
          <p>
            {t(
              "Собирайте документы, фото и видео в папки и открывайте их на любом своём компьютере.",
              "Organize documents, photos and videos in folders and open them on any of your computers.",
            )}
          </p>
        </div>
        <div className="assurance">
          <ShieldCheck />
          {t(
            "Сессия защищена на этом компьютере",
            "Session protected on this computer",
          )}
        </div>
      </div>
      <section className="onboard">
        <div className="language">
          <Button
            variant="ghost"
            onClick={() => set("lang", lang === "ru" ? "en" : "ru")}
          >
            <Globe2 />
            {lang === "ru" ? "English" : "Русский"}
          </Button>
        </div>
        <form onSubmit={submit} key={stage} autoComplete="off">
          <div className="steps">
            {[
              t("Данные", "Details"),
              t("Вход", "Sign in"),
              t("Хранилище", "Storage"),
            ].map((s, i) => (
              <div key={s} className={index >= i ? "current" : ""}>
                <b>{index > i ? <Check size={14} /> : i + 1}</b>
                {s}
              </div>
            ))}
          </div>
          <h1>{titles[stage]}</h1>
          <p>{notes[stage]}</p>
          <FieldGroup>
            {stage === "credentials" && (
              <>
                <Field>
                  <FieldLabel htmlFor="api_id">API ID</FieldLabel>
                  <Input
                    name="api_id"
                    id="api_id"
                    required
                    inputMode="numeric"
                    pattern="[0-9]+"
                    placeholder="12345678"
                  />
                </Field>
                <Field>
                  <FieldLabel htmlFor="api_hash">API Hash</FieldLabel>
                  <div className="secret">
                    <Input
                      name="api_hash"
                      id="api_hash"
                      required
                      pattern="[a-fA-F0-9]{32}"
                      type={visible ? "text" : "password"}
                      placeholder={t("32 символа", "32 characters")}
                    />
                    <Button
                      type="button"
                      aria-label="API Hash"
                      variant="ghost"
                      size="icon"
                      onClick={() => show(!visible)}
                    >
                      {visible ? <EyeOff /> : <Eye />}
                    </Button>
                  </div>
                </Field>
                <a
                  href="https://my.telegram.org/apps"
                  rel="noreferrer"
                  target="_blank"
                >
                  {t("Получить API ID и API Hash", "Get API ID and API Hash")}
                  <ArrowUpRight size={16} />
                </a>
                <Field>
                  <FieldLabel htmlFor="phone">
                    {t("Номер телефона", "Phone number")}
                  </FieldLabel>
                  <Input
                    type="tel"
                    name="phone"
                    id="phone"
                    required
                    placeholder="+7 900 000 00 00"
                  />
                </Field>
              </>
            )}
            {index === 1 && (
              <Input
                aria-label={titles[stage]}
                required
                autoFocus
                name={stage}
                type={stage === "password" ? "password" : "text"}
                autoComplete={stage === "code" ? "one-time-code" : "off"}
              />
            )}
            {index === 2 && (
              <>
                {choose(
                  t("Канал файлов", "Files channel"),
                  files,
                  F,
                  "TeleDrive Storage",
                )}
                {choose(
                  t("Канал каталога", "Catalog channel"),
                  meta,
                  M,
                  "TeleDrive Metadata",
                )}
                {!!meta && (
                  <label>
                    <input type="checkbox" name="init" />{" "}
                    {t(
                      "Если каталог пуст, создать новый",
                      "Initialize if empty",
                    )}
                  </label>
                )}
                <p>
                  {t(
                    "Используйте приватные каналы без других участников и автоудаления. Файлы в Telegram не защищены сквозным шифрованием.",
                    "Use private channels without other members or auto-delete. Telegram cloud files are not end-to-end encrypted.",
                  )}
                </p>
              </>
            )}
          </FieldGroup>
          {(err || error || status?.error || channels.error) && (
            <p role="alert">
              {err ||
                error ||
                explain(status?.error || channels.error?.message || "")}
            </p>
          )}
          {stage !== "starting" && (
            <Button
              disabled={busy || channels.isFetching}
              className="w-full"
              size="lg"
            >
              {busy ? <LoaderCircle className="animate-spin" /> : null}
              {index === 2
                ? t("Подключить", "Connect")
                : t("Продолжить", "Continue")}
              <ArrowRight data-icon="inline-end" />
            </Button>
          )}
          {index > 0 && (
            <Button
              type="button"
              variant="ghost"
              disabled={busy}
              onClick={() => void send("auth/logout", {})}
            >
              {t("Вернуться к началу", "Start over")}
            </Button>
          )}
          {status?.error && (
            <Button
              type="button"
              variant="outline"
              onClick={() => void send("auth/resume", {})}
            >
              {t("Повторить подключение", "Reconnect")}
            </Button>
          )}
          {index === 0 && (
            <small>
              <LockKeyhole size={15} />
              {t(
                "Данные для входа передаются только в Telegram.",
                "Sign-in details are sent only to Telegram.",
              )}
            </small>
          )}
        </form>
      </section>
    </main>
  );
}
