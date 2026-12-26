"use client";

import Link from "next/link";
import { FormEvent, useEffect, useRef, useState } from "react";

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://127.0.0.1:8000";

type Diet = "veg" | "jain" | "eggetarian" | "nonveg";

type Profile = {
  email: string | null;
  address: string | null;
  city: string | null;
  diet: Diet;
  allergens: string[];
  default_budget: number;
};

type Cart = {
  items: Array<{
    dish_id: string;
    name: string;
    quantity: number;
    unit_price: number;
    line_total: number;
  }>;
  subtotal: number;
};

type ChatMessage = {
  id: string;
  role: "user" | "assistant";
  content: string;
};

type Activity = {
  id: string;
  name: string;
  arguments?: unknown;
  result?: unknown;
};

type AgentEvent = {
  type: string;
  conversation_id?: string;
  content?: string;
  name?: string;
  id?: string;
  arguments?: unknown;
  result?: unknown;
  detail?: string;
  provider_status_code?: number;
  rate_limit_period?: "daily" | "per_minute" | "unknown";
  retryable?: boolean;
};

async function apiRequest<T>(
  path: string,
  token: string | null,
  init: RequestInit = {},
): Promise<T> {
  const headers = new Headers(init.headers);
  headers.set("Content-Type", "application/json");
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  const response = await fetch(`${API_URL}${path}`, {
    ...init,
    headers,
    cache: "no-store",
  });
  if (!response.ok) {
    const body = (await response.json().catch(() => null)) as
      | { detail?: string }
      | null;
    throw new Error(body?.detail ?? `Request failed (${response.status})`);
  }
  return (await response.json()) as T;
}

function formatRupees(value: number): string {
  return `₹${value.toLocaleString("en-IN")}`;
}

export default function Home() {
  const [token, setToken] = useState<string | null>(null);
  const [authMode, setAuthMode] = useState<"login" | "signup">("signup");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [profile, setProfile] = useState<Profile | null>(null);
  const [address, setAddress] = useState("");
  const [city, setCity] = useState("");
  const [cities, setCities] = useState<string[]>([]);
  const [citiesLoading, setCitiesLoading] = useState(true);
  const [citiesError, setCitiesError] = useState("");
  const [diet, setDiet] = useState<Diet>("veg");
  const [allergens, setAllergens] = useState("");
  const [budget, setBudget] = useState("500");
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [draft, setDraft] = useState("");
  const [activities, setActivities] = useState<Activity[]>([]);
  const [cart, setCart] = useState<Cart | null>(null);
  const [cartNotice, setCartNotice] = useState("");
  const [cartActionDishId, setCartActionDishId] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");
  const scrollRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    let active = true;
    void apiRequest<string[]>("/api/cities", null)
      .then((availableCities) => {
        if (active) {
          setCities(availableCities);
        }
      })
      .catch((error: unknown) => {
        if (active) {
          setCitiesError(
            error instanceof Error ? error.message : "Could not load cities",
          );
        }
      })
      .finally(() => {
        if (active) {
          setCitiesLoading(false);
        }
      });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    if (!token) {
      return;
    }
    void loadProfile(token);
    void loadCart(token);
  }, [token]);

  useEffect(() => {
    scrollRef.current?.scrollTo({
      top: scrollRef.current.scrollHeight,
      behavior: "smooth",
    });
  }, [messages]);

  async function loadProfile(currentToken: string) {
    try {
      const next = await apiRequest<Profile>("/api/profile", currentToken);
      setProfile(next);
      setAddress(next.address ?? "");
      setCity(next.city ?? "");
      setDiet(next.diet);
      setAllergens(next.allergens.join(", "));
      setBudget(String(next.default_budget));
    } catch (error) {
      setNotice(error instanceof Error ? error.message : "Could not load profile");
    }
  }

  async function loadCart(currentToken: string) {
    try {
      const next = await apiRequest<Cart>("/api/cart", currentToken);
      setCart(next);
      setCartNotice("");
    } catch (error) {
      setCartNotice(error instanceof Error ? error.message : "Could not load cart");
    }
  }

  async function changeCartItem(
    dishId: string,
    action: "add" | "remove",
  ) {
    if (!token) {
      return;
    }
    setCartActionDishId(dishId);
    setCartNotice("");
    try {
      const next = await apiRequest<Cart>(
        action === "add"
          ? "/api/cart/items"
          : `/api/cart/items/${encodeURIComponent(dishId)}`,
        token,
        action === "add"
          ? {
              method: "POST",
              body: JSON.stringify({ dish_id: dishId, quantity: 1 }),
            }
          : { method: "DELETE" },
      );
      setCart(next);
    } catch (error) {
      setCartNotice(
        error instanceof Error ? error.message : "Could not update cart",
      );
    } finally {
      setCartActionDishId(null);
    }
  }

  async function handleAuth(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setNotice("");
    try {
      const isSignup = authMode === "signup";
      const response = await apiRequest<{ token: string }>(
        isSignup ? "/api/auth/signup" : "/api/auth/login",
        null,
        {
          method: "POST",
          body: JSON.stringify(
            isSignup
              ? {
                  email,
                  password,
                  address,
                  city,
                  diet,
                  allergens: splitAllergens(allergens),
                  default_budget: Number(budget),
                }
              : { email, password },
          ),
        },
      );
      setToken(response.token);
      setPassword("");
    } catch (error) {
      setNotice(error instanceof Error ? error.message : "Sign in failed");
    } finally {
      setBusy(false);
    }
  }

  function splitAllergens(value: string): string[] {
    return value
      .split(",")
      .map((item) => item.trim())
      .filter(
        (item) => item && item !== "-" && item.toLocaleLowerCase() !== "none",
      );
  }

  async function saveProfile(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!token) {
      return;
    }
    setBusy(true);
    setNotice("");
    try {
      const next = await apiRequest<Profile>("/api/profile", token, {
        method: "PATCH",
        body: JSON.stringify({
          address,
          city,
          diet,
          allergens: splitAllergens(allergens),
          default_budget: Number(budget),
        }),
      });
      setProfile(next);
      setNotice("Profile saved.");
    } catch (error) {
      setNotice(error instanceof Error ? error.message : "Could not save profile");
    } finally {
      setBusy(false);
    }
  }

  async function sendMessage(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!token || busy || !draft.trim()) {
      return;
    }
    const message = draft.trim();
    const replyId = `assistant-${Date.now()}`;
    const userId = `user-${Date.now()}`;
    setDraft("");
    setActivities([]);
    setBusy(true);
    setMessages((current) => [
      ...current,
      { id: userId, role: "user", content: message },
      { id: replyId, role: "assistant", content: "" },
    ]);

    try {
      const response = await fetch(`${API_URL}/api/genie/chat`, {
        method: "POST",
        headers: {
          Authorization: `Bearer ${token}`,
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          message,
          conversation_id: conversationId,
        }),
      });
      if (!response.ok) {
        const body = (await response.json().catch(() => null)) as
          | { detail?: string }
          | null;
        throw new Error(body?.detail ?? `Chat failed (${response.status})`);
      }
      if (!response.body) {
        throw new Error("The chat stream was unavailable");
      }

      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";
      const handleEvent = (event: AgentEvent) => {
        if (event.type === "conversation" && event.conversation_id) {
          setConversationId(event.conversation_id);
        } else if (event.type === "token" && event.content) {
          setMessages((current) =>
            current.map((item) =>
              item.id === replyId
                ? { ...item, content: item.content + event.content }
                : item,
            ),
          );
        } else if (event.type === "assistant" && event.content) {
          setMessages((current) =>
            current.map((item) =>
              item.id === replyId ? { ...item, content: event.content! } : item,
            ),
          );
        } else if (event.type === "tool_call" && event.name) {
          const id = event.id ?? `${event.name}-${Date.now()}`;
          setActivities((current) => [
            ...current,
            { id, name: event.name!, arguments: event.arguments },
          ]);
        } else if (event.type === "tool_result" && event.name) {
          setActivities((current) => {
            const next = [...current];
            let index = event.id
              ? next.findIndex((item) => item.id === event.id)
              : -1;
            if (index < 0) {
              for (let candidate = next.length - 1; candidate >= 0; candidate--) {
                if (next[candidate].name === event.name && !next[candidate].result) {
                  index = candidate;
                  break;
                }
              }
            }
            if (index < 0) {
              next.push({
                id: event.id ?? `${event.name}-${Date.now()}`,
                name: event.name!,
                result: event.result,
              });
            } else {
              next[index] = { ...next[index], result: event.result };
            }
            return next;
          });
          void loadCart(token);
        } else if (event.type === "error" && event.detail) {
          setMessages((current) =>
            current.map((item) =>
              item.id === replyId ? { ...item, content: event.detail! } : item,
            ),
          );
        }
      };

      while (true) {
        const { value, done } = await reader.read();
        buffer += decoder.decode(value, { stream: !done });
        let boundary = buffer.indexOf("\n\n");
        while (boundary >= 0) {
          const block = buffer.slice(0, boundary);
          buffer = buffer.slice(boundary + 2);
          const data = block
            .split(/\r?\n/)
            .filter((line) => line.startsWith("data:"))
            .map((line) => line.slice(5).trimStart())
            .join("\n");
          if (data) {
            handleEvent(JSON.parse(data) as AgentEvent);
          }
          boundary = buffer.indexOf("\n\n");
        }
        if (done) {
          break;
        }
      }
    } catch (error) {
      const messageText =
        error instanceof Error ? error.message : "The chat request failed";
      setMessages((current) =>
        current.map((item) =>
          item.id === replyId
            ? {
                ...item,
                content: item.content
                  ? `${item.content}\n${messageText}`
                  : messageText,
              }
            : item,
        ),
      );
    } finally {
      setBusy(false);
      void loadCart(token);
    }
  }

  function signOut() {
    setToken(null);
    setProfile(null);
    setMessages([]);
    setActivities([]);
    setCart(null);
    setCartNotice("");
    setConversationId(null);
  }

  if (!token) {
    return (
      <main className="auth-page">
        <div className="auth-card">
          <Link className="brand" href="/">
            <span className="brand-mark">t.</span>
            <span>twiggy genie</span>
          </Link>
          <p className="eyebrow">YOUR FOOD, YOUR WAY</p>
          <h1>{authMode === "signup" ? "A better kind of craving." : "Welcome back."}</h1>
          <p className="auth-copy">
            Find a meal that fits your taste, your table, and your budget.
          </p>
          <div className="auth-tabs" role="tablist" aria-label="Account">
            <button
              className={authMode === "signup" ? "active" : ""}
              onClick={() => setAuthMode("signup")}
              type="button"
            >
              Sign up
            </button>
            <button
              className={authMode === "login" ? "active" : ""}
              onClick={() => setAuthMode("login")}
              type="button"
            >
              Log in
            </button>
          </div>
          <form className="form-stack" onSubmit={handleAuth}>
            <label>
              Email
              <input
                autoComplete="email"
                onChange={(event) => setEmail(event.target.value)}
                required
                type="email"
                value={email}
              />
            </label>
            <label>
              Password
              <input
                autoComplete={authMode === "signup" ? "new-password" : "current-password"}
                minLength={authMode === "signup" ? 8 : 1}
                onChange={(event) => setPassword(event.target.value)}
                required
                type="password"
                value={password}
              />
            </label>
            {authMode === "signup" && (
              <>
                <div className="field-row">
                  <label>
                    City
                    <select
                      onChange={(event) => setCity(event.target.value)}
                      value={city}
                    >
                      <option value="">
                        {citiesLoading ? "Loading cities…" : "Select a city"}
                      </option>
                      {cities.map((availableCity) => (
                        <option key={availableCity} value={availableCity}>
                          {availableCity}
                        </option>
                      ))}
                    </select>
                  </label>
                  <label>
                    Diet
                    <select
                      onChange={(event) => setDiet(event.target.value as Diet)}
                      value={diet}
                    >
                      <option value="veg">Vegetarian</option>
                      <option value="jain">Jain</option>
                      <option value="eggetarian">Eggetarian</option>
                      <option value="nonveg">Non-vegetarian</option>
                    </select>
                  </label>
                </div>
                {citiesError && <p className="notice error">{citiesError}</p>}
                <label>
                  Delivery address <span className="optional">optional</span>
                  <input
                    onChange={(event) => setAddress(event.target.value)}
                    value={address}
                  />
                </label>
                <div className="field-row">
                  <label>
                    Allergens <span className="optional">comma separated</span>
                    <input
                      onChange={(event) => setAllergens(event.target.value)}
                      placeholder="peanuts, shellfish"
                      value={allergens}
                    />
                  </label>
                  <label>
                    Usual budget <span className="optional">₹</span>
                    <input
                      min="0"
                      onChange={(event) => setBudget(event.target.value)}
                      type="number"
                      value={budget}
                    />
                  </label>
                </div>
              </>
            )}
            {notice && <p className="notice error">{notice}</p>}
            <button className="button primary wide" disabled={busy} type="submit">
              {busy
                ? "One moment…"
                : authMode === "signup"
                  ? "Create your account"
                  : "Log in"}
            </button>
          </form>
          <p className="auth-footnote">
            Your sign-in token stays in this browser session.
          </p>
        </div>
      </main>
    );
  }

  return (
    <main className="workspace">
      <header className="topbar">
        <Link className="brand" href="/">
          <span className="brand-mark">t.</span>
          <span>twiggy genie</span>
        </Link>
        <div className="topbar-right">
          <span className="online-dot" />
          <span className="online-label">Genie is ready</span>
          <button className="button quiet" onClick={signOut} type="button">
            Sign out
          </button>
        </div>
      </header>

      <div className="dashboard">
        <aside className="side-panel profile-panel">
          <div className="panel-heading">
            <div>
              <p className="eyebrow">YOUR SETTINGS</p>
              <h2>Your profile</h2>
            </div>
            <span className="panel-icon">✳</span>
          </div>
          <p className="panel-description">
            Your preferences travel with every recommendation.
          </p>
          <form className="form-stack profile-form" onSubmit={saveProfile}>
            <label>
              Email
              <input disabled value={profile?.email ?? ""} />
            </label>
            <label>
              Delivery address
              <input
                onChange={(event) => setAddress(event.target.value)}
                value={address}
              />
            </label>
            <label>
              City
              <select
                onChange={(event) => setCity(event.target.value)}
                value={city}
              >
                <option value="">Select a city</option>
                {cities.map((availableCity) => (
                  <option key={availableCity} value={availableCity}>
                    {availableCity}
                  </option>
                ))}
              </select>
            </label>
            {citiesError && <p className="notice error">{citiesError}</p>}
            <label>
              Diet
              <select
                onChange={(event) => setDiet(event.target.value as Diet)}
                value={diet}
              >
                <option value="veg">Vegetarian</option>
                <option value="jain">Jain</option>
                <option value="eggetarian">Eggetarian</option>
                <option value="nonveg">Non-vegetarian</option>
              </select>
            </label>
            <label>
              Allergens <span className="optional">comma separated</span>
              <input
                onChange={(event) => setAllergens(event.target.value)}
                value={allergens}
              />
            </label>
            <label>
              Usual budget <span className="optional">₹</span>
              <input
                min="0"
                onChange={(event) => setBudget(event.target.value)}
                type="number"
                value={budget}
              />
            </label>
            <button className="button outline wide" disabled={busy} type="submit">
              Save preferences
            </button>
          </form>
          {notice && <p className="notice">{notice}</p>}
        </aside>

        <section className="chat-panel">
          <div className="chat-heading">
            <div className="genie-avatar">✳</div>
            <div>
              <p className="eyebrow">YOUR PERSONAL FOOD GUIDE</p>
              <h1>What sounds good?</h1>
            </div>
          </div>
          <p className="chat-intro">
            Ask for a dish, a mood, or a budget. We’ll figure out the rest together.
          </p>
          <div className="conversation" ref={scrollRef}>
            {messages.length === 0 ? (
              <div className="welcome-card">
                <span className="sparkle">✦</span>
                <h2>Made for your kind of hungry.</h2>
                <p>
                  Try “Find me a mild paneer dinner under ₹500” or “I’m in the
                  mood for something comforting.”
                </p>
                <div className="suggestions">
                  <button
                    onClick={() => setDraft("Find me a mild veg dinner under ₹500")}
                    type="button"
                  >
                    Mild dinner under ₹500
                  </button>
                  <button
                    onClick={() => setDraft("Show me highly rated restaurants nearby")}
                    type="button"
                  >
                    Highly rated nearby
                  </button>
                </div>
              </div>
            ) : (
              messages.map((item) => (
                <article
                  className={`message ${item.role}`}
                  key={item.id}
                  aria-live={item.role === "assistant" ? "polite" : undefined}
                >
                  {item.role === "assistant" && <span className="message-star">✳</span>}
                  <p>{item.content || (busy ? " " : "")}</p>
                  {item.role === "assistant" && item.id === messages.at(-1)?.id && busy && (
                    <span className="typing-dots" aria-label="Genie is responding">
                      <i />
                      <i />
                      <i />
                    </span>
                  )}
                </article>
              ))
            )}
            {activities.length > 0 && (
              <div className="activity-list" aria-label="Tool activity">
                <p className="activity-title">GENIE ACTIVITY</p>
                {activities.map((activity) => (
                  <details className="activity-item" key={activity.id}>
                    <summary>
                      <span className="activity-check">✓</span>
                      <code>{activity.name}</code>
                      <span className="activity-state">
                        {activity.result === undefined ? "running" : "complete"}
                      </span>
                    </summary>
                    <pre>
                      {JSON.stringify(
                        {
                          arguments: activity.arguments,
                          result: activity.result,
                        },
                        null,
                        2,
                      )}
                    </pre>
                  </details>
                ))}
              </div>
            )}
          </div>
          <form className="composer" onSubmit={sendMessage}>
            <textarea
              aria-label="Message Genie"
              disabled={busy}
              onChange={(event) => setDraft(event.target.value)}
              onKeyDown={(event) => {
                if (event.key === "Enter" && !event.shiftKey) {
                  event.preventDefault();
                  event.currentTarget.form?.requestSubmit();
                }
              }}
              placeholder="Tell Genie what you’re craving…"
              rows={2}
              value={draft}
            />
            <div className="composer-footer">
              <span>Enter to send · Shift + Enter for a new line</span>
              <button
                aria-label="Send message"
                className="send-button"
                disabled={busy || !draft.trim()}
                type="submit"
              >
                {busy ? "…" : "↑"}
              </button>
            </div>
          </form>
          <p className="chat-disclaimer">
            You’ll always review the order before Genie places it.
          </p>
        </section>

        <aside className="side-panel cart-panel">
          <div className="panel-heading">
            <div>
              <p className="eyebrow">READY WHEN YOU ARE</p>
              <h2>Your cart</h2>
            </div>
            <span className="cart-count">{cart?.items.length ?? 0}</span>
          </div>
          {!cart?.items.length ? (
            <div className="empty-cart">
              <span className="plate-icon">◉</span>
              <h3>A little room for something lovely.</h3>
              <p>Your picks will show up here as you chat with Genie.</p>
            </div>
          ) : (
            <>
              <div className="cart-items">
                {cart.items.map((item) => (
                  <div className="cart-item" key={item.dish_id}>
                    <div className="cart-item-mark">•</div>
                    <div className="cart-item-copy">
                      <strong>{item.name}</strong>
                      <span>
                        {item.quantity} × {formatRupees(item.unit_price)}
                      </span>
                    </div>
                    <strong className="line-total">
                      {formatRupees(item.line_total)}
                    </strong>
                    <div className="cart-item-actions">
                      <button
                        aria-label={`Add one ${item.name}`}
                        className="cart-item-action"
                        disabled={cartActionDishId !== null}
                        onClick={() => void changeCartItem(item.dish_id, "add")}
                        title="Add one"
                        type="button"
                      >
                        +
                      </button>
                      <button
                        aria-label={`Remove ${item.name} from cart`}
                        className="cart-item-action remove"
                        disabled={cartActionDishId !== null}
                        onClick={() => void changeCartItem(item.dish_id, "remove")}
                        title="Remove from cart"
                        type="button"
                      >
                        ×
                      </button>
                    </div>
                  </div>
                ))}
              </div>
              <div className="cart-total">
                <span>Subtotal</span>
                <strong>{formatRupees(cart.subtotal)}</strong>
              </div>
              <p className="cart-hint">
                Use + to add one more or × to remove a dish. You can also ask Genie
                to change quantities or swap dishes.
              </p>
            </>
          )}
          {cartNotice && <p className="notice error">{cartNotice}</p>}
        </aside>
      </div>
    </main>
  );
}
