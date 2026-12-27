import { CopyButton, Group, Text, Tooltip, UnstyledButton } from "@mantine/core";
import { IconCheck, IconCopy } from "@tabler/icons-react";
import { formatCode } from "../teams.js";

/** A team's join code, in groups of four. A click on the number copies it (the 12 digits, without spaces). */
export function TeamCode({ code, size = "lg", ...rest }) {
  const shown = formatCode(code);
  return (
    <CopyButton value={code} timeout={2000}>
      {({ copied, copy }) => (
        <Tooltip label={copied ? "Скопировано" : "Нажмите, чтобы скопировать"} withArrow>
          <UnstyledButton onClick={copy} className="team-code" aria-label={`Код команды ${shown}. Скопировать`} {...rest}>
            <Group gap={8} wrap="nowrap">
              <Text ff="monospace" fw={700} size={size} className="team-code-digits">{shown}</Text>
              {copied ? (
                <IconCheck size={16} color="var(--mantine-color-teal-6)" />
              ) : (
                <IconCopy size={16} color="var(--mantine-color-dimmed)" />
              )}
            </Group>
          </UnstyledButton>
        </Tooltip>
      )}
    </CopyButton>
  );
}
