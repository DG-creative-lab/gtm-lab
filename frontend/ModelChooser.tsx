import { useEffect, useRef, useState } from "react";
import { ArrowUpRight, Check } from "lucide-react";
import { post, workspaceFetch, type Route, type Workspace } from "./workspace";

export type ModelConnection =
  | { route: "openai" | "openrouter"; key: string }
  | { route: "openrouter"; handle: string };

function discard(handle: string) {
  void workspaceFetch("/api/openrouter/disconnect", {
    method: "POST",
    keepalive: true,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ handle }),
  }).catch(() => {
    // A closed page loses its handle. The server also expires abandoned entries.
  });
}

export function useConnectionCleanup(connection?: ModelConnection) {
  const handle =
    connection && "handle" in connection ? connection.handle : undefined;
  useEffect(() => {
    if (!handle) return;
    const release = () => discard(handle);
    window.addEventListener("pagehide", release);
    return () => {
      window.removeEventListener("pagehide", release);
      release();
    };
  }, [handle]);
}

// Keep the draft and the strict reviewer cookie in the original tab. The popup
// cannot navigate its opener. Only a short-lived code crosses the channel.
export function ConnectOpenRouter({
  connected,
}: {
  connected: (handle: string) => void;
}) {
  const current = useRef<(() => void) | undefined>(undefined);
  const [waiting, setWaiting] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => () => current.current?.(), []);

  async function connect() {
    if (current.current) return;
    const popup = window.open(
      "about:blank",
      "_blank",
      "popup,width=620,height=760",
    );
    if (!popup) {
      setError("Allow pop-ups for GTM Lab and try again.");
      return;
    }
    popup.opener = null;
    setError("");
    setWaiting(true);
    let ticket: string | undefined;
    let channel: BroadcastChannel | undefined;
    const timer = window.setTimeout(
      () => fail("Connection timed out. Try again."),
      600000,
    );
    function cancel() {
      window.clearTimeout(timer);
      channel?.close();
      popup?.close();
      if (ticket) discard(ticket);
      current.current = undefined;
    }
    function fail(
      message = "Couldn’t connect to OpenRouter. Please try again.",
    ) {
      if (current.current !== cancel) return;
      cancel();
      setWaiting(false);
      setError(message);
    }
    current.current = cancel;
    try {
      const start = await post("/api/openrouter/start", {});
      if (!start.ok) return fail();
      const data = await start.json();
      if (current.current !== cancel) return discard(data.ticket);
      ticket = data.ticket;
      const url = new URL(data.url);
      const state = url.searchParams.get("state");
      if (
        url.origin !== "https://openrouter.ai" ||
        url.pathname !== "/auth" ||
        !state
      )
        return fail();
      const callback = new URL(url.searchParams.get("callback_url") || "");
      if (callback.origin !== window.location.origin) return fail();
      channel = new BroadcastChannel(
        "gtm-openrouter-" + callback.pathname.split("/").pop(),
      );
      channel.onmessage = async ({ data }) => {
        if (current.current !== cancel) return;
        channel?.close();
        if (!data?.code || data.state !== state)
          return fail("Approval cancelled. You can stay offline.");
        try {
          const response = await post("/api/openrouter/complete", {
            ticket,
            state,
            code: data.code,
          });
          if (!response.ok) return fail();
          const { handle } = await response.json();
          if (current.current !== cancel) return discard(handle);
          ticket = undefined;
          cancel();
          connected(handle);
        } catch {
          fail();
        }
      };
      popup.location.replace(url.href);
    } catch {
      fail();
    }
  }

  return (
    <div className="routerConnect">
      <p>
        {waiting
          ? "Approve in the OpenRouter window. If you closed it, cancel here and try again."
          : "Choose a spending limit on OpenRouter. We suggest $1 and one hour. This tab can use the connection for up to an hour."}
      </p>
      {error && <p role="alert">{error}</p>}
      {waiting ? (
        <button
          onClick={() => {
            current.current?.();
            setWaiting(false);
          }}
        >
          Cancel connection
        </button>
      ) : (
        <button className="primary" onClick={connect}>
          Connect OpenRouter <ArrowUpRight />
        </button>
      )}
    </div>
  );
}

export function ModelChooser({
  data,
  route,
  models,
  connection,
  select,
}: {
  data: Workspace;
  route: Route;
  models: Record<Route, string>;
  connection?: ModelConnection;
  select: (route: Route, next?: ModelConnection) => void;
}) {
  const [choice, choose] = useState(route);
  const [secret, setSecret] = useState("");
  const [manual, setManual] = useState(false);
  const active = choice === connection?.route;
  const oauth = choice === "openrouter" && !manual;
  const needsKey = choice === "openai" || (choice === "openrouter" && manual);
  const valid =
    /^sk-[A-Za-z0-9_-]{20,512}$/.test(secret) &&
    secret.startsWith("sk-or-") === (choice === "openrouter");
  const options: Route[] = ["offline"];
  if (data.personal) options.push("personal");
  if (!data.pilot || data.hosted) options.push("openrouter", "openai");
  return (
    <div className="modelChoices">
      <p className="sub">
        The analyst explains saved evidence. Connecting a model does not collect
        shopper answers. Use Shopper platforms to see what is measured.
      </p>
      {options.map((id) => (
        <button
          key={id}
          className={"row choice " + (choice === id ? "selected" : "")}
          aria-pressed={choice === id}
          onClick={() => {
            choose(id);
            setSecret("");
            setManual(false);
          }}
        >
          <span>
            {models[id]}
            <small>
              {id === "offline"
                ? "Explore saved evidence for free"
                : id === "personal"
                  ? "OpenAI · uses the local development key"
                  : data.model.name +
                    (id === "openrouter"
                      ? " · sign in with OpenRouter"
                      : " · enter your API key")}
            </small>
          </span>
          {choice === id && <Check />}
        </button>
      ))}
      {choice !== "offline" && (
        <p className="sub">
          Each message can use up to five paid requests.{" "}
          {choice === "openrouter"
            ? "OpenRouter and OpenAI receive"
            : "OpenAI receives"}{" "}
          your question, campaign materials, up to four recent turns and
          relevant findings. Answers and any reasoning summaries are saved in
          your chat.
        </p>
      )}
      {needsKey && (
        <label>
          {active ? "Replace session key (optional)" : "Session API key"}
          <input
            type="password"
            autoComplete="off"
            spellCheck={false}
            value={secret}
            placeholder="Kept in memory until reload"
            onChange={(e) => setSecret(e.target.value.trim())}
          />
          <small>
            GTM Lab sends your key to the server for each live turn. Disconnect
            or reload to clear it.
          </small>
          {secret && !valid && (
            <small role="alert">
              Check that this is a{" "}
              {choice === "openrouter" ? "valid OpenRouter" : "valid OpenAI"}{" "}
              key.
            </small>
          )}
        </label>
      )}
      {oauth && !active ? (
        <>
          <ConnectOpenRouter
            connected={(handle) =>
              select("openrouter", { route: "openrouter", handle })
            }
          />
          {!data.hosted && (
            <button onClick={() => setManual(true)}>
              Enter an OpenRouter key instead
            </button>
          )}
        </>
      ) : (
        <>
          {oauth && active && (
            <p className="sub">
              Connected for this tab. Disconnecting clears access here. You can
              revoke the key in OpenRouter settings.
            </p>
          )}
          <button
            className="primary"
            disabled={needsKey && (!active || !!secret) && !valid}
            onClick={() =>
              select(
                choice,
                needsKey && secret
                  ? { route: choice, key: secret }
                  : active
                    ? connection
                    : undefined,
              )
            }
          >
            Use {models[choice]}
          </button>
        </>
      )}
      {connection && (
        <button onClick={() => select("offline")}>
          Disconnect {connection.route === "openrouter" ? "OpenRouter" : "key"}
        </button>
      )}
    </div>
  );
}
