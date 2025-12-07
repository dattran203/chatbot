import React, { useState } from 'react'
import ChatPage from './components/ChatPage.jsx'
import AdminModal from './components/AdminModal.jsx'

export default function App() {
  const [showAdmin, setShowAdmin] = useState(false);
  return (
    <div className="min-h-screen bg-slate-100">
      <header className="header-gradient text-white">
        <div className="mx-auto max-w-6xl px-4 py-3 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <img src="../image/utc-logo.png" alt="UTC Logo" className="w-10 h-10 rounded-full object-cover"/>
            <div>
              <p className="text-xs opacity-90">Trường Đại học Giao thông vận tải</p>
              <h1 className="font-semibold text-lg tracking-wide">Hệ thống thông tin sinh viên</h1>
            </div>
          </div>
          <div className="text-sm">Admin: <a className="underline" href="mailto:support@st.utc.edu.vn">Trần Văn Đạt - 211214176</a></div>
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-4">
        {/* Hero tiles - static placeholders to mirror sample image */}
        <div className="grid grid-cols-1 md:grid-cols-3 gap-6 mt-8">
          <div className="aspect-[16/9] bg-white shadow rounded-lg overflow-hidden">
            <div className="w-full h-full bg-[url('https://images.unsplash.com/photo-1434030216411-0b793f4b4173?q=80&w=1200&auto=format&fit=crop')] bg-cover bg-center" />
          </div>
          <div className="grid grid-rows-2 gap-6">
            <div className="bg-utcTeal text-white rounded-lg shadow flex items-center justify-center text-xl font-semibold">
              ĐK VÉ XE BUÝT
            </div>
            <div className="bg-orange-500 text-white rounded-lg shadow flex items-center justify-center text-xl font-semibold">
              THÔNG TIN
            </div>
          </div>
          <div className="aspect-[16/9] bg-white shadow rounded-lg overflow-hidden">
            <div className="w-full h-full bg-[url('https://images.unsplash.com/photo-1448932223592-d1fc686e76ea?q=80&w=1200&auto=format&fit=crop')] bg-cover bg-center" />
          </div>
        </div>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-6 mt-6">
          <div className="aspect-[16/9] bg-white shadow rounded-lg overflow-hidden">
            <div className="w-full h-full bg-[url('https://images.unsplash.com/photo-1497633762265-9d179a990aa6?q=80&w=1200&auto=format&fit=crop')] bg-cover bg-center" />
          </div>
          <div className="aspect-[16/9] bg-white shadow rounded-lg overflow-hidden">
            <div className="w-full h-full bg-[url('https://images.unsplash.com/photo-1553877522-43269d4ea984?q=80&w=1200&auto=format&fit=crop')] bg-cover bg-center" />
          </div>
          <div className="grid grid-cols-2 gap-6">
            <div className="bg-utcTeal text-white rounded-lg shadow flex items-center justify-center text-xl font-semibold">KHẢO SÁT</div>
            <div className="bg-fuchsia-600 text-white rounded-lg shadow flex items-center justify-center text-xl font-semibold">GIẤY XNSV</div>
          </div>
        </div>
      </main>

      <footer className="py-6 text-center text-slate-400 text-xs">
          © 2025 UTC Student Handbook Bot. 
          <button 
            onClick={() => setShowAdmin(true)} 
            className="ml-2 underline hover:text-utcTeal cursor-pointer"
          >
              Admin Login
          </button>
      </footer>

      <ChatPage />

      <AdminModal isOpen={showAdmin} onClose={() => setShowAdmin(false)} />
    </div>
  )
}



