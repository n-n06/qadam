import { ActionIcon, Anchor, Stack, Text, TextInput, Tooltip } from "@mantine/core";
import { IconExternalLink, IconLink } from "@tabler/icons-react";
import { deliverableLabel, isLink } from "../deliverable.js";

const stop = (e) => e.stopPropagation(); // the card or row around the link opens the task

/** A small link to the task's result on a board card or a backlog row; nothing when there is none. */
export function DeliverableIcon({ url, size = "sm" }) {
  if (!isLink(url)) return null;
  const label = deliverableLabel(url);
  return (
    <Tooltip label={`Результат: ${label}`} withArrow>
      <ActionIcon
        component="a"
        href={url}
        target="_blank"
        rel="noopener noreferrer"
        variant="subtle"
        size={size}
        aria-label={`Открыть результат: ${label}`}
        onClick={stop}
        onKeyDown={stop}
        draggable={false}
      >
        <IconLink size={14} />
      </ActionIcon>
    </Tooltip>
  );
}

/** The result on the task card: a link to open, and a field to set it for whoever may edit the task. */
export function DeliverableField({ task, editable, onSave }) {
  const url = task.deliverable_url ?? "";
  const link = isLink(url) ? (
    <Anchor href={url} target="_blank" rel="noopener noreferrer" size="sm" style={{ display: "inline-flex", gap: 4 }}>
      <IconExternalLink size={16} />
      {deliverableLabel(url)}
    </Anchor>
  ) : null;

  if (!editable) {
    return (
      <Stack gap={2}>
        <Text size="sm" fw={500}>Результат</Text>
        {link ?? <Text size="sm" c="dimmed">Не указан</Text>}
      </Stack>
    );
  }
  return (
    <Stack gap={6}>
      <TextInput
        key={url}
        label="Результат"
        description="Ссылка на документ Google, pull request на GitHub или другую готовую работу"
        placeholder="https://"
        leftSection={<IconLink size={16} />}
        defaultValue={url}
        onBlur={(e) => e.currentTarget.value.trim() !== url && onSave(e.currentTarget.value.trim())}
        onKeyDown={(e) => e.key === "Enter" && e.currentTarget.blur()}
      />
      {link}
    </Stack>
  );
}
