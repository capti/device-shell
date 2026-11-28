/** Оболочка: шапка с профилем и выходом + боковая навигация по маршруту. */

import {
  AppShell as MantineAppShell,
  AppShellHeader,
  AppShellNavbar,
  AppShellSection,
  Box,
  Burger,
  Button,
  Group,
  NavLink,
  Text,
  UnstyledButton,
} from '@mantine/core'
import { useDisclosure, useMediaQuery } from '@mantine/hooks'
import { useState } from 'react'
import { Outlet, useLocation, useNavigate, Link } from 'react-router'
import { notifications } from '@mantine/notifications'
import { useQueryClient } from '@tanstack/react-query'

import { ApiError } from '../api/client'
import { logout } from '../api/auth'
import type { UserBrief } from '../api/auth'
import { NotificationsBell } from './NotificationsBell'

const NAV_ITEMS: { label: string; to: string; adminOnly?: boolean }[] = [
  { label: 'Дашборд', to: '/dashboard', adminOnly: true },
  { label: 'Устройства', to: '/devices' },
  { label: 'Люди', to: '/people' },
  { label: 'Отчёты', to: '/reports' },
  { label: 'Мои', to: '/me' },
]

export function AppShellFrame({ user }: { user: UserBrief }) {
  const location = useLocation()
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const [busy, setBusy] = useState(false)
  const [mobileNavOpened, { close: closeMobileNav, toggle: toggleMobileNav }] =
    useDisclosure(false)
  const isMobile = useMediaQuery('(max-width: 47.99em)')

  const signOut = async () => {
    setBusy(true)
    try {
      await logout()
      queryClient.clear()
      navigate('/login', { replace: true })
    } catch (cause) {
      const message = cause instanceof ApiError ? cause.message : 'Ошибка сети. Повторите попытку'
      notifications.show({ message, color: 'red' })
    } finally {
      setBusy(false)
    }
  }

  return (
    <MantineAppShell
      className="app-shell"
      header={{ height: 60 }}
      navbar={{
        width: 240,
        breakpoint: 'sm',
        collapsed: { mobile: !mobileNavOpened },
      }}
      padding={{ base: 'sm', sm: 'lg' }}
    >
      <AppShellHeader>
        <Group h="100%" px={{ base: 'sm', sm: 'md' }} gap="xs" wrap="nowrap" justify="space-between">
          <Group gap="sm" wrap="nowrap" miw={0}>
            <Burger
              hiddenFrom="sm"
              size="sm"
              opened={mobileNavOpened}
              onClick={toggleMobileNav}
              aria-label={mobileNavOpened ? 'Закрыть меню' : 'Открыть меню'}
              aria-controls="primary-navigation"
              aria-expanded={mobileNavOpened}
            />
            <Text fw={700} hiddenFrom="sm">
              QA
            </Text>
            <Text fw={700} visibleFrom="sm" truncate>
              QA Тестовые устройства
            </Text>
          </Group>
          <Group gap="xs" wrap="nowrap" miw={0}>
            <NotificationsBell />
            <UnstyledButton
              component={Link}
              to="/me"
              aria-label={`Профиль: ${user.full_name}`}
              className="app-shell-profile-link"
            >
              <Text size="sm" c="dimmed" truncate className="app-shell-profile-name">
                {user.full_name}
                {user.role === 'admin' ? ' · админ' : ''}
              </Text>
            </UnstyledButton>
            <Button
              variant="default"
              size="compact-sm"
              px={{ base: 'xs', sm: 'sm' }}
              loading={busy}
              onClick={signOut}
            >
              Выйти
            </Button>
          </Group>
        </Group>
      </AppShellHeader>
      <AppShellNavbar
        component="nav"
        id="primary-navigation"
        aria-label="Основная навигация"
        aria-hidden={isMobile && !mobileNavOpened}
        inert={isMobile && !mobileNavOpened}
      >
        <AppShellSection grow>
          {NAV_ITEMS.filter(
            (item) => !item.adminOnly || user.role === 'admin',
          ).map((item) => (
            <NavLink
              key={item.to}
              component={Link}
              to={item.to}
              label={item.label}
              active={isActive(location.pathname, item.to)}
              className="app-shell-nav-link"
              onClick={closeMobileNav}
            />
          ))}
        </AppShellSection>
        <AppShellSection p="md">
          <Box>Тестовый учёт устройств</Box>
        </AppShellSection>
      </AppShellNavbar>
      <MantineAppShell.Main>
        <Outlet />
      </MantineAppShell.Main>
    </MantineAppShell>
  )
}

function isActive(pathname: string, to: string): boolean {
  if (pathname === to) return true
  return pathname.startsWith(`${to}/`)
}
