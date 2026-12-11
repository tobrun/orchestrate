import type { Messages } from "./messages.ts";

export type Handler<Payload> = (payload: Payload) => void | Promise<void>;

export type Unsubscribe = () => void;

export interface Bus<M extends object = Messages> {
  /**
   * Delivers `payload` to every handler subscribed to `topic` at the time of the call.
   * No handler runs before this method returns. The promise resolves once all handlers
   * have settled and rejects with an `AggregateError` if any of them failed (D-0012).
   */
  publish<T extends keyof M>(topic: T, payload: M[T]): Promise<void>;
  subscribe<T extends keyof M>(topic: T, handler: Handler<M[T]>): Unsubscribe;
}

export function createBus<M extends object = Messages>(): Bus<M> {
  const handlers = new Map<keyof M, Set<Handler<never>>>();

  return {
    async publish(topic, payload) {
      const recipients = [...(handlers.get(topic) ?? [])] as Handler<
        typeof payload
      >[];
      // Yield first so delivery is asynchronous even when every handler is synchronous.
      await Promise.resolve();
      const results = await Promise.allSettled(
        recipients.map(async (handler) => handler(payload)),
      );
      const errors = results
        .filter((result) => result.status === "rejected")
        .map((result) => result.reason as unknown);
      if (errors.length > 0) {
        throw new AggregateError(
          errors,
          `${errors.length} handler(s) failed for topic "${String(topic)}"`,
        );
      }
    },

    subscribe(topic, handler) {
      let set = handlers.get(topic);
      if (set === undefined) {
        set = new Set();
        handlers.set(topic, set);
      }
      const entry = handler as Handler<never>;
      set.add(entry);
      return () => {
        set.delete(entry);
      };
    },
  };
}
