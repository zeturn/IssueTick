import { useAuth } from '../hooks/useAuth'
import { useSearchParams } from 'react-router-dom'
import { useI18n } from '../i18n'
import Button from '../components/ui/Button'

const LOGIN_ERROR_KEYS: Record<string, string> = {
  invalid_state: 'login.error.invalid_state',
  token_exchange_failed: 'login.error.token_exchange_failed',
  userinfo_failed: 'login.error.userinfo_failed',
}

function resolveLoginErrorMessage(t: (key: string, params?: Record<string, string | number>) => string, errorCode: string | null): string | null {
  if (!errorCode) return null
  if (LOGIN_ERROR_KEYS[errorCode]) return t(LOGIN_ERROR_KEYS[errorCode])
  if (errorCode.startsWith('token_exchange_failed_')) {
    const status = errorCode.replace('token_exchange_failed_', '')
    return t('login.error.token_exchange_failed_status', { status })
  }
  if (errorCode.startsWith('userinfo_failed_')) {
    const status = errorCode.replace('userinfo_failed_', '')
    return t('login.error.userinfo_failed_status', { status })
  }
  return t('login.error.fallback', { code: errorCode })
}

export default function LoginPage() {
  const { login } = useAuth()
  const { t } = useI18n()
  const [searchParams] = useSearchParams()
  const errorMessage = resolveLoginErrorMessage(t, searchParams.get('error'))

  return (
    <main className="flex min-h-screen items-center justify-center bg-white px-6 py-12">
      <section className="w-full max-w-xl">
        <h1 className="text-3xl font-semibold tracking-tight text-surface-100">{t('login.title')}</h1>
        <p className="mt-2 text-base text-surface-400">{t('login.subtitle')}</p>

        {errorMessage && (
          <div className="mt-6 rounded-2xl bg-red-50 px-4 py-3 text-left text-sm text-red-700">
            {errorMessage}
          </div>
        )}

        <div className="mt-8 flex items-center gap-3">
          <Button onClick={login} icon={
            <LogInIcon />
          } aria-label={t('login.button')}>
            {t('login.button')}
          </Button>
          <span className="text-xs text-surface-400">{t('login.securedBy')}</span>
        </div>
      </section>
    </main>
  )
}

function LogInIcon() {
  return (
    <svg className="h-5 w-5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.8} aria-hidden="true">
      <path strokeLinecap="round" strokeLinejoin="round" d="M15.75 9V5.25A2.25 2.25 0 0 0 13.5 3h-6a2.25 2.25 0 0 0-2.25 2.25v13.5A2.25 2.25 0 0 0 7.5 21h6a2.25 2.25 0 0 0 2.25-2.25V15m3 0 3-3m0 0-3-3m3 3H9" />
    </svg>
  )
}
