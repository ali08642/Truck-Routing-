export const CHECKPOINT_OPEN_DELAY_MS = 100;
export const CHECKPOINT_CLOSE_DELAY_MS = 2000;

export interface PopupTimerScheduler {
  openDelayMs: number;
  closeDelayMs: number;
}

export function createCheckpointPopupScheduler(
  openDelayMs = CHECKPOINT_OPEN_DELAY_MS,
  closeDelayMs = CHECKPOINT_CLOSE_DELAY_MS
) {
  let openTimer: ReturnType<typeof setTimeout> | null = null;
  let closeTimer: ReturnType<typeof setTimeout> | null = null;
  let activeKey: string | null = null;
  let pinnedKey: string | null = null;

  const clearOpen = () => {
    if (openTimer) clearTimeout(openTimer);
    openTimer = null;
  };
  const clearClose = () => {
    if (closeTimer) clearTimeout(closeTimer);
    closeTimer = null;
  };

  return {
    openDelayMs,
    closeDelayMs,
    clearOpen,
    clearClose,
    scheduleOpen(key: string, open: (key: string) => void) {
      clearOpen();
      clearClose();
      openTimer = setTimeout(() => {
        if (!pinnedKey) {
          activeKey = key;
          open(key);
        }
      }, openDelayMs);
    },
    scheduleClose(key: string, close: (key: string) => void) {
      clearClose();
      closeTimer = setTimeout(() => {
        if (pinnedKey !== key) {
          activeKey = null;
          close(key);
        }
      }, closeDelayMs);
    },
    pin(key: string) {
      pinnedKey = key;
      activeKey = key;
    },
    unpin(key: string) {
      if (pinnedKey === key) pinnedKey = null;
    },
    close(key: string, close: (key: string) => void) {
      if (pinnedKey === key) pinnedKey = null;
      if (activeKey === key) {
        activeKey = null;
        close(key);
      }
    },
    getActiveKey() {
      return activeKey;
    },
    getPinnedKey() {
      return pinnedKey;
    },
  };
}
