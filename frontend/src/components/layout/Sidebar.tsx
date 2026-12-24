import { NavLink } from 'react-router-dom'
import type { ReactNode } from 'react'
import LayoutDashboard from '@zeturn/watercolor-icons-lucide-react/LayoutDashboard'
import Ticket from '@zeturn/watercolor-icons-lucide-react/Ticket'
import Plus from '@zeturn/watercolor-icons-lucide-react/Plus'
import Settings from '@zeturn/watercolor-icons-lucide-react/Settings'
import Tag from '@zeturn/watercolor-icons-lucide-react/Tag'
import UsersRound from '@zeturn/watercolor-icons-lucide-react/UsersRound'
import Languages from '@zeturn/watercolor-icons-lucide-react/Languages'
import LogOut from '@zeturn/watercolor-icons-lucide-react/LogOut'
import { useAuth } from '../../hooks/useAuth'
import { useI18n } from '../../i18n'
import Avatar from '../ui/Avatar'
import Button from '../ui/Button'

const iconProps = { size: 20, strokeWidth: 1.8 }

const navItems: { path: string; labelKey: string; icon: ReactNode; roles: string[] }[] = [
  { path: '/', labelKey: 'nav.dashboard', icon: <LayoutDashboard {...iconProps} />, roles: ['user', 'handler', 'lead', 'admin'] },
  { path: '/tickets', labelKey: 'nav.tickets', icon: <Ticket {...iconProps} />, roles: ['user', 'handler', 'lead', 'admin'] },
  { path: '/tickets/new', labelKey: 'nav.newTicket', icon: <Plus {...iconProps} />, roles: ['user', 'handler', 'lead', 'admin'] },
  { path: '/admin', labelKey: 'nav.admin', icon: <Settings {...iconProps} />, roles: ['admin', 'lead'] },
  { path: '/admin/categories', labelKey: 'nav.categories', icon: <Tag {...iconProps} />, roles: ['admin'] },
  { path: '/admin/users', labelKey: 'nav.users', icon: <UsersRound {...iconProps} />, roles: ['admin'] },
]

export default function Sidebar() {
  const { user, logout } = useAuth()
  const { t, locale, toggleLocale } = useI18n()
  const filteredNav = navItems.filter((item) => user && item.roles.includes(user.role))

  return (
    <aside className="issuetick-sidebar fixed bottom-0 left-0 right-0 z-40 flex h-14 items-center bg-white px-2 md:bottom-auto md:top-0 md:h-screen md:w-[68px] md:flex-col md:px-0">
      <nav className="flex min-w-0 flex-1 items-center justify-center gap-1 overflow-visible md:flex-col md:justify-start md:gap-1 md:pt-4">
        {filteredNav.map((item, index) => (
          <NavLink
            key={item.path}
            to={item.path}
            end={item.path === '/'}
            title={t(item.labelKey)}
            aria-label={t(item.labelKey)}
            className={({ isActive }) => [
              'sidebar-nav-link rounded-xl text-surface-300 transition-colors hover:bg-surface-900 hover:text-surface-100',
              isActive ? 'bg-surface-900 text-surface-100' : '',
              index === 3 ? 'md:mt-4' : '',
            ].filter(Boolean).join(' ')}
          >
            {item.icon}
            <span className="sidebar-label">{t(item.labelKey)}</span>
          </NavLink>
        ))}
      </nav>

      <div className="sidebar-bottom hidden w-full flex-col items-center gap-1 md:flex">
        <div className="mb-1 flex justify-center py-2" title={user?.name || user?.email || t('common.account')}>
          <Avatar name={user?.name || user?.email || '?'} url={user?.avatar_url} size="sm" />
        </div>
        <Button
          variant="ghost"
          size="sm"
          icon={<Languages size={18} strokeWidth={1.8} />}
          aria-label={locale === 'zh' ? 'English' : '中文'}
          onClick={toggleLocale}
        >
          {locale === 'zh' ? 'English' : '中文'}
        </Button>
        <Button
          variant="ghost"
          size="sm"
          icon={<LogOut size={18} strokeWidth={1.8} />}
          aria-label={t('common.logout')}
          onClick={logout}
        >
          {t('common.logout')}
        </Button>
      </div>
    </aside>
  )
}
