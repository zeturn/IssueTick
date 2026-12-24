import { isValidElement, type ButtonHTMLAttributes, type ReactNode } from 'react'
import { Button as WcButton, type ButtonProps as WcButtonProps } from '@zeturn/watercolor-react'
import ArrowLeft from '@zeturn/watercolor-icons-lucide-react/ArrowLeft'
import ArrowRight from '@zeturn/watercolor-icons-lucide-react/ArrowRight'
import Check from '@zeturn/watercolor-icons-lucide-react/Check'
import Copy from '@zeturn/watercolor-icons-lucide-react/Copy'
import ExternalLink from '@zeturn/watercolor-icons-lucide-react/ExternalLink'
import LogIn from '@zeturn/watercolor-icons-lucide-react/LogIn'
import LogOut from '@zeturn/watercolor-icons-lucide-react/LogOut'
import MoreHorizontal from '@zeturn/watercolor-icons-lucide-react/MoreHorizontal'
import Pencil from '@zeturn/watercolor-icons-lucide-react/Pencil'
import Plus from '@zeturn/watercolor-icons-lucide-react/Plus'
import RotateCcw from '@zeturn/watercolor-icons-lucide-react/RotateCcw'
import Search from '@zeturn/watercolor-icons-lucide-react/Search'
import Send from '@zeturn/watercolor-icons-lucide-react/Send'
import Save from '@zeturn/watercolor-icons-lucide-react/Save'
import Trash2 from '@zeturn/watercolor-icons-lucide-react/Trash2'
import UserRound from '@zeturn/watercolor-icons-lucide-react/UserRound'
import X from '@zeturn/watercolor-icons-lucide-react/X'

type ButtonVariant = 'primary' | 'secondary' | 'ghost' | 'danger' | 'success' | 'warning'
type ButtonSize = 'sm' | 'md' | 'lg'

interface ButtonProps extends Omit<ButtonHTMLAttributes<HTMLButtonElement>, 'color'> {
  variant?: ButtonVariant
  size?: ButtonSize
  loading?: boolean
  icon?: ReactNode
  fullWidth?: boolean
  children?: ReactNode
}

const styleMap: Record<ButtonVariant, { variant: WcButtonProps['variant']; buttonStyle: 'default' | 'outlined' | 'filled' }> = {
  primary: { variant: 'primary', buttonStyle: 'filled' },
  secondary: { variant: 'secondary', buttonStyle: 'outlined' },
  ghost: { variant: 'text', buttonStyle: 'default' },
  success: { variant: 'success', buttonStyle: 'filled' },
  warning: { variant: 'warning', buttonStyle: 'filled' },
  danger: { variant: 'error', buttonStyle: 'filled' },
}

function textFrom(children: ReactNode): string {
  if (typeof children === 'string' || typeof children === 'number') return String(children)
  if (Array.isArray(children)) return children.map(textFrom).join(' ')
  if (isValidElement(children)) return textFrom((children.props as { children?: ReactNode }).children)
  return ''
}

function getLabel(children: ReactNode, ariaLabel?: string, title?: string) {
  if (ariaLabel?.trim()) return ariaLabel.trim()
  return textFrom(children).trim() || title?.trim() || 'Action'
}

function iconFor(label: string) {
  const value = label.toLowerCase()
  const iconProps = { size: 18, strokeWidth: 1.8, 'aria-hidden': true as const }
  if (/delete|remove|trash|删除|移除/.test(value)) return <Trash2 {...iconProps} />
  if (/logout|sign out|退出|登出/.test(value)) return <LogOut {...iconProps} />
  if (/login|sign in|continue|登录/.test(value)) return <LogIn {...iconProps} />
  if (/save|保存|update|更新/.test(value)) return <Save {...iconProps} />
  if (/copy|复制/.test(value)) return <Copy {...iconProps} />
  if (/assign|分配/.test(value)) return <UserRound {...iconProps} />
  if (/edit|修改|编辑/.test(value)) return <Pencil {...iconProps} />
  if (/search|filter|搜索|筛选/.test(value)) return <Search {...iconProps} />
  if (/refresh|reload|刷新/.test(value)) return <RotateCcw {...iconProps} />
  if (/send|submit|reply|发送|提交|回复/.test(value)) return <Send {...iconProps} />
  if (/cancel|close|dismiss|取消|关闭/.test(value)) return <X {...iconProps} />
  if (/confirm|done|完成|确认/.test(value)) return <Check {...iconProps} />
  if (/back|previous|上一|返回/.test(value)) return <ArrowLeft {...iconProps} />
  if (/next|下一/.test(value)) return <ArrowRight {...iconProps} />
  if (/create|new|add|新增|创建/.test(value)) return <Plus {...iconProps} />
  if (/open|view|查看|打开|全部/.test(value)) return <ExternalLink {...iconProps} />
  return <MoreHorizontal {...iconProps} />
}

export default function Button({
  variant = 'primary',
  size = 'md',
  loading = false,
  icon,
  fullWidth = false,
  children,
  className = '',
  'aria-label': ariaLabel,
  title,
  ...props
}: ButtonProps) {
  const mapped = styleMap[variant]
  const label = getLabel(children, ariaLabel, title)
  return (
    <WcButton
      variant={mapped.variant}
      buttonStyle={mapped.buttonStyle}
      size={size}
      loading={loading}
      fullWidth={fullWidth}
      startIcon={icon ?? iconFor(label)}
      className={'wc-icon-reveal-button ' + className}
      aria-label={label}
      title={title ?? label}
      {...props}
    >
      <span className="wc-icon-reveal-button__label" aria-hidden="true">{children ?? label}</span>
    </WcButton>
  )
}
