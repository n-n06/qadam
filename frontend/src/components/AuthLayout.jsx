import { Box, Group, Paper, SimpleGrid, Stack, Text, ThemeIcon, Title } from "@mantine/core";
import { IconChecklist, IconMicrophone, IconSparkles } from "@tabler/icons-react";

const FEATURES = [
  { icon: IconMicrophone, text: "Звонок записывается и распознаётся Whisper" },
  { icon: IconSparkles, text: "ИИ предлагает задачи из разговора" },
  { icon: IconChecklist, text: "Человек проверяет — только потом бэклог" },
];

/** The sign-in and registration pages: the product on the left (wide screens), the form on the right. */
export function AuthLayout({ children }) {
  return (
    <SimpleGrid cols={{ base: 1, md: 2 }} spacing={0} mih="100vh">
      <Box className="login-hero" visibleFrom="md" p={56}>
        <Stack justify="space-between" h="100%">
          <Group gap="sm">
            <ThemeIcon size={40} radius="md" color="white" variant="white">
              <Text fw={800} c="indigo">Q</Text>
            </ThemeIcon>
            <Text fw={700} size="xl" c="white">Qadam</Text>
          </Group>
          <Stack gap="xl">
            <Title order={1} c="white" fz={40} lh={1.15}>
              От встречи —<br />к задачам на доске
            </Title>
            <Stack gap="md">
              {FEATURES.map(({ icon: Icon, text }) => (
                <Group key={text} gap="sm" wrap="nowrap">
                  <ThemeIcon variant="white" color="indigo" radius="xl" size={34}>
                    <Icon size={18} />
                  </ThemeIcon>
                  <Text c="white" opacity={0.92}>{text}</Text>
                </Group>
              ))}
            </Stack>
          </Stack>
          <Text size="xs" c="white" opacity={0.7}>Qadam · meeting-to-task платформа</Text>
        </Stack>
      </Box>

      <Stack justify="center" align="center" p="xl">
        <Paper w="100%" maw={400} p={0} bg="transparent">
          {children}
        </Paper>
      </Stack>
    </SimpleGrid>
  );
}
