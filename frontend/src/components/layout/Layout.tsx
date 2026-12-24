import type { ReactNode } from 'react'
import Sidebar from './Sidebar'

interface LayoutProps {
  children: ReactNode
}

export default function Layout({ children }: LayoutProps) {
  return (
    <div className="min-h-screen console-shell text-surface-100">
      <Sidebar />
      <main className="workspace-main min-h-screen pb-16 md:ml-[68px] md:pb-0">
        <div className="w-full p-4 md:p-7 lg:p-10">
          {children}
        </div>
      </main>
    </div>
  )
}
