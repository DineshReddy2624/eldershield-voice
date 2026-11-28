export interface PushSubscribeResult {
  supported: boolean;
  permission: NotificationPermission | "unsupported";
  subscribed: boolean;
  isIosBrowserTab: boolean;
  message: string;
}

function urlBase64ToUint8Array(base64String: string): Uint8Array<ArrayBuffer> {
  const padding = "=".repeat((4 - (base64String.length % 4)) % 4);
  const base64 = (base64String + padding).replace(/-/g, "+").replace(/_/g, "/");
  const rawData = window.atob(base64);
  const buffer = new ArrayBuffer(rawData.length);
  const outputArray = new Uint8Array(buffer);
  for (let i = 0; i < rawData.length; i++) {
    outputArray[i] = rawData.charCodeAt(i);
  }
  return outputArray;
}

export function isIosNonStandalone(): boolean {
  if (typeof navigator === "undefined" || typeof window === "undefined") return false;
  const ua = navigator.userAgent;
  const isIos = /iPad|iPhone|iPod/.test(ua);
  const isStandalone =
    window.matchMedia("(display-mode: standalone)").matches ||
    (navigator as unknown as { standalone?: boolean }).standalone === true;
  return isIos && !isStandalone;
}

export async function subscribeFamilyPush(): Promise<PushSubscribeResult> {
  const isIosBrowserTab = isIosNonStandalone();

  if (typeof window === "undefined" || !("Notification" in window)) {
    return {
      supported: false,
      permission: "unsupported",
      subscribed: false,
      isIosBrowserTab,
      message: isIosBrowserTab
        ? "On iPhone (iOS 16.4+), push notifications only work after adding this app to your Home Screen."
        : "Notifications are not supported in this browser.",
    };
  }

  const permission = await Notification.requestPermission();
  if (permission !== "granted") {
    return {
      supported: true,
      permission,
      subscribed: false,
      isIosBrowserTab,
      message: "Notification permission was not granted.",
    };
  }

  if (!("serviceWorker" in navigator) || !("PushManager" in window)) {
    return {
      supported: false,
      permission,
      subscribed: false,
      isIosBrowserTab,
      message: "Browser permission granted, but PushManager is unavailable here.",
    };
  }

  const vapidKey = process.env.NEXT_PUBLIC_VAPID_PUBLIC_KEY;
  if (!vapidKey) {
    return {
      supported: true,
      permission,
      subscribed: true,
      isIosBrowserTab,
      message: "Notifications enabled (set NEXT_PUBLIC_VAPID_PUBLIC_KEY for Web Push).",
    };
  }

  try {
    const reg = await navigator.serviceWorker.ready;
    await reg.pushManager.subscribe({
      userVisibleOnly: true,
      applicationServerKey: urlBase64ToUint8Array(vapidKey),
    });
    return {
      supported: true,
      permission,
      subscribed: true,
      isIosBrowserTab,
      message: "Push notifications active on this device.",
    };
  } catch {
    return {
      supported: true,
      permission,
      subscribed: false,
      isIosBrowserTab,
      message: "Permission granted, but push subscription could not be registered.",
    };
  }
}
