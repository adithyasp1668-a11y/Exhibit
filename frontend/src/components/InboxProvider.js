"use client";

import { createContext, useContext, useState } from "react";

const InboxContext = createContext(null);
export const defaults = {
  queue: "all", query: "", service: "", severity: "", from: "", to: "", history: false,
};

// Survive client-side navigation between cases without storing searches on disk.
export function InboxProvider({ children }) {
  const state = useState(defaults);
  return <InboxContext.Provider value={state}>{children}</InboxContext.Provider>;
}

export function useInboxFilters() {
  const [filters, setFilters] = useContext(InboxContext);
  return [filters, patch => setFilters(previous => ({ ...previous, ...patch }))];
}
