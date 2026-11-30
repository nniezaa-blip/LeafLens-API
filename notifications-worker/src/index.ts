interface Env {
  API: Fetcher;
  NOTIFICATIONS_SERVICE_TOKEN: string;
  FIREBASE_SERVICE_ACCOUNT: string;
}

interface DueNotification {
  user_id: string;
  problem: string;
  title: string;
  body: string;
  route: string;
  tokens: string[];
}

interface ServiceAccount {
  project_id: string;
  client_email: string;
  private_key: string;
}

const encoder = new TextEncoder();

function base64UrlEncode(input: string | Uint8Array): string {
  const bytes = typeof input === "string" ? encoder.encode(input) : input;
  let binary = "";
  for (const byte of bytes) binary += String.fromCharCode(byte);
  return btoa(binary).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

async function createServiceAccountAssertion(account: ServiceAccount): Promise<string> {
  const now = Math.floor(Date.now() / 1000);
  const header = base64UrlEncode(JSON.stringify({ alg: "RS256", typ: "JWT" }));
  const claims = base64UrlEncode(
    JSON.stringify({
      iss: account.client_email,
      scope: "https://www.googleapis.com/auth/firebase.messaging",
      aud: "https://oauth2.googleapis.com/token",
      iat: now,
      exp: now + 3600,
    }),
  );
  const unsigned = `${header}.${claims}`;
  const keyData = account.private_key.replace(/-----[^-]+-----/g, "").replace(/\s+/g, "");
  const binary = Uint8Array.from(atob(keyData), (char) => char.charCodeAt(0));
  const key = await crypto.subtle.importKey(
    "pkcs8",
    binary,
    { name: "RSASSA-PKCS1-v1_5", hash: "SHA-256" },
    false,
    ["sign"],
  );
  const signature = await crypto.subtle.sign(
    "RSASSA-PKCS1-v1_5",
    key,
    encoder.encode(unsigned),
  );
  return `${unsigned}.${base64UrlEncode(new Uint8Array(signature))}`;
}

async function getAccessToken(account: ServiceAccount): Promise<string> {
  const assertion = await createServiceAccountAssertion(account);
  const response = await fetch("https://oauth2.googleapis.com/token", {
    method: "POST",
    headers: { "content-type": "application/x-www-form-urlencoded" },
    body: new URLSearchParams({
      grant_type: "urn:ietf:params:oauth:grant-type:jwt-bearer",
      assertion,
    }),
  });
  if (!response.ok) {
    throw new Error(`Google token request failed: ${response.status}`);
  }
  const data = (await response.json()) as { access_token: string };
  return data.access_token;
}

async function sendFcm(
  projectId: string,
  accessToken: string,
  token: string,
  notification: DueNotification,
): Promise<boolean> {
  const response = await fetch(
    `https://fcm.googleapis.com/v1/projects/${projectId}/messages:send`,
    {
      method: "POST",
      headers: {
        authorization: `Bearer ${accessToken}`,
        "content-type": "application/json",
      },
      body: JSON.stringify({
        message: {
          token,
          notification: {
            title: notification.title,
            body: notification.body,
          },
          data: {
            route: notification.route,
            problem: notification.problem,
          },
          android: { priority: "high" },
        },
      }),
    },
  );
  if (!response.ok) {
    console.error(`FCM send failed: ${response.status}`);
    return false;
  }
  return true;
}

async function evaluate(env: Env): Promise<DueNotification[]> {
  const response = await env.API.fetch(
    new Request("https://lextari-api/internal/notifications/evaluate", {
      method: "POST",
      headers: { "X-Notifications-Token": env.NOTIFICATIONS_SERVICE_TOKEN },
    }),
  );
  if (!response.ok) {
    console.error(`Notification evaluation failed: ${response.status}`);
    return [];
  }
  const data = (await response.json()) as { notifications?: DueNotification[] };
  return data.notifications ?? [];
}

async function acknowledge(env: Env, notification: DueNotification): Promise<void> {
  const response = await env.API.fetch(
    new Request("https://lextari-api/internal/notifications/ack", {
      method: "POST",
      headers: {
        "X-Notifications-Token": env.NOTIFICATIONS_SERVICE_TOKEN,
        "content-type": "application/json",
      },
      body: JSON.stringify({
        user_id: notification.user_id,
        problem: notification.problem,
      }),
    }),
  );
  if (!response.ok) {
    console.error(`Notification acknowledgement failed: ${response.status}`);
  }
}

async function run(env: Env): Promise<void> {
  const notifications = await evaluate(env);
  if (notifications.length === 0) return;
  const account = JSON.parse(env.FIREBASE_SERVICE_ACCOUNT) as ServiceAccount;
  const accessToken = await getAccessToken(account);
  for (const notification of notifications) {
    let delivered = false;
    for (const token of notification.tokens) {
      if (await sendFcm(account.project_id, accessToken, token, notification)) {
        delivered = true;
      }
    }
    if (delivered) await acknowledge(env, notification);
  }
}

export default {
  async scheduled(_event: ScheduledController, env: Env, _ctx: ExecutionContext) {
    try {
      await run(env);
    } catch (error) {
      console.error("Notification run failed", error);
    }
  },
} satisfies ExportedHandler<Env>;
