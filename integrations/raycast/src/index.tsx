import { ActionPanel, Action, List, getPreferenceValues, showToast, Toast } from "@raycast/api";
import { useState, useEffect } from "react";
import fetch from "node-fetch";

interface AmberProcessStep {
  command?: string;
  instruction: string;
}

interface AmberItem {
  id: string;
  type: string;
  record_kind?: string;
  title: string;
  payload?: string;
  objective?: string;
  steps?: AmberProcessStep[];
  source_url?: string;
  notes?: string;
  tags?: string;
  use_count?: number;
}

interface Preferences {
  apiUrl?: string;
}

export default function Command() {
  const preferences = getPreferenceValues<Preferences>();
  const baseUrl = preferences.apiUrl || "http://127.0.0.1:7474";

  const [searchText, setSearchText] = useState("");
  const [items, setItems] = useState<AmberItem[]>([]);
  const [isLoading, setIsLoading] = useState(true);

  useEffect(() => {
    async function fetchItems() {
      setIsLoading(true);
      try {
        const url = searchText.trim()
          ? `${baseUrl}/api/search?q=${encodeURIComponent(searchText.trim())}&scope=all&limit=25`
          : `${baseUrl}/api/items?limit=25`;

        const res = await fetch(url);
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const data = (await res.json()) as { items?: AmberItem[]; results?: AmberItem[] };
        setItems(data.results || data.items || []);
      } catch (err) {
        showToast({
          style: Toast.Style.Failure,
          title: "Amber Daemon Offline",
          message: `Could not connect to ${baseUrl}`,
        });
        setItems([]);
      } finally {
        setIsLoading(false);
      }
    }

    const timer = setTimeout(fetchItems, 120);
    return () => clearTimeout(timer);
  }, [searchText, baseUrl]);

  async function touchItem(id: string, isProcess = false) {
    try {
      const endpoint = isProcess
        ? `${baseUrl}/api/processes/${id}/touch`
        : `${baseUrl}/api/items/${id}/touch`;
      await fetch(endpoint, { method: "POST" });
    } catch {
      // Ignore background touch errors
    }
  }

  return (
    <List
      isLoading={isLoading}
      onSearchTextChange={setSearchText}
      searchBarPlaceholder="Search preserved commands, processes, quotes, and notes..."
      throttle
    >
      {items.map((item) => {
        const isProcess = item.record_kind === "process" || item.type === "process";
        const primaryText =
          item.payload || item.steps?.[0]?.command || item.objective || "";
        return (
          <List.Item
            key={item.id}
            title={item.title}
            subtitle={primaryText.replace(/\n/g, " ")}
            accessories={[
              { tag: item.type },
              item.use_count ? { text: `Used ${item.use_count}x` } : {},
            ]}
            actions={
              <ActionPanel>
                <Action.CopyToClipboard
                  title={isProcess ? "Copy Step Command / Objective" : "Copy Payload to Clipboard"}
                  content={primaryText}
                  onCopy={() => touchItem(item.id, isProcess)}
                />
                {item.source_url && /^https?:\/\//i.test(item.source_url) && (
                  <Action.OpenInBrowser
                    title="Open Source Link"
                    url={item.source_url}
                    onOpen={() => touchItem(item.id, isProcess)}
                  />
                )}
                {item.notes && (
                  <Action.CopyToClipboard
                    title="Copy Notes"
                    content={item.notes}
                    shortcut={{ modifiers: ["cmd"], key: "n" }}
                  />
                )}
              </ActionPanel>
            }
          />
        );
      })}
    </List>
  );
}
