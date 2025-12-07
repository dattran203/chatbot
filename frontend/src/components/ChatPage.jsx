import React, { useMemo, useRef, useState, useEffect } from 'react'
import axios from 'axios'
import Message from './Message.jsx'

const API_BASE = import.meta.env.VITE_API_BASE || 'http://localhost:8000'

export default function ChatPage() {
  const [open, setOpen] = useState(false)
  const [messages, setMessages] = useState([
    { role: 'assistant', content: 'Xin chào! Hãy hỏi tôi về Sổ tay sinh viên.' },
  ])
  const [input, setInput] = useState('')
  const [loading, setLoading] = useState(false)
  const sessionRef = useRef('')
  const scrollRef = useRef(null)
  
  // 👇 THÊM STATES MỚI CHO MODAL
  const [modalImageBase64, setModalImageBase64] = useState(null);

  // Hàm xử lý khi ảnh được click
  const handleImageClick = (base64Data) => {
    setModalImageBase64(base64Data);
    };



  useEffect(() => {
    if (scrollRef.current) {
      scrollRef.current.scrollTop = scrollRef.current.scrollHeight
    }
  }, [messages, open])

  async function sendMessage() {
    const text = input.trim()
    if (!text) return
    setInput('')
    const nextMsgs = [...messages, { role: 'user', content: text }]
    setMessages(nextMsgs)
    setLoading(true)

    try {
      // Try WebSocket streaming first
      const wsUrl = API_BASE.replace('http', 'ws') + '/ws/chat'
      try {
        await new Promise((resolve, reject) => {
          let done = false
          const ws = new WebSocket(wsUrl)
          let assistantIndex = -1

          ws.onopen = () => {
            ws.send(JSON.stringify({ message: text, session_id: sessionRef.current || undefined }))
          }

          ws.onmessage = (event) => {
            try {
              const data = JSON.parse(event.data)
                if (data.type === 'meta') {
                  sessionRef.current = data.session_id || sessionRef.current
                  // Start assistant message placeholder
                  assistantIndex = nextMsgs.length
                  const imageResults = (data.images || []).map((img) => ({
                    type: 'image_result',
                    page: img.page,
                    source: img.source,
                    relevant_text: img.relevant_text,
                    image_base64: img.image_base64,
                  }))
                  setMessages([...nextMsgs, { role: 'assistant', content: '', imageResults: imageResults }])
                  if (data.sources?.length) {
                    // Append sources at the end later
                    ws._sources = data.sources
                  }
              } else if (data.type === 'token') {
                // Append token to assistant content
                setMessages((prev) => {
                  const copy = prev.slice()
                  const current = copy[assistantIndex]
                  if (current) {
                    copy[assistantIndex] = { ...current, content: (current.content || '') + data.text }
                  }
                  return copy
                })
              } else if (data.type === 'done') {
                done = true
                if (ws._sources && ws._sources.length) {
                  setMessages((prev) => {
                    const copy = prev.slice()
                    const current = copy[assistantIndex]
                    const appendix = '\n\nNguồn:' + ws._sources.map((s) => `\n- ${s}`).join('')
                    copy[assistantIndex] = { ...current, content: current.content + appendix }
                    return copy
                  })
                }
                ws.close()
                resolve()
              } else if (data.type === 'error') {
                reject(new Error(data.error || 'WS error'))
              }
            } catch (err) {
              reject(err)
            }
          }

          ws.onerror = (e) => {
            if (!done) reject(new Error('WebSocket error'))
          }
          ws.onclose = () => {
            if (!done) reject(new Error('WebSocket closed'))
          }
        })
      } catch (wsErr) {
        // Fallback to HTTP
        const res = await axios.post(`${API_BASE}/chat`, {
          message: text,
          session_id: sessionRef.current || undefined,
        })
        sessionRef.current = res.data.session_id
        const sources = (res.data.sources || []).map((s) => `\n- ${s}`).join('')
        const imageResults = (res.data.images || []).map((img) => ({
          type: 'image_result',
          page: img.page,
          source: img.source,
          relevant_text: img.relevant_text,
          image_base64: img.image_base64,
        }))
        setMessages([
          ...nextMsgs,
          {
            role: 'assistant',
            content: `${res.data.answer}${sources ? `\n\nNguồn:${sources}` : ''}`,
            imageResults: imageResults,
          },
        ])
      }
    } catch (e) {
      setMessages([...nextMsgs, { role: 'assistant', content: 'Xin lỗi, có lỗi xảy ra.' }])
    } finally {
      setLoading(false)
    }
  }

  function handleKey(e) {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      sendMessage()
    }
  }

  return (
    <>
      {/* Floating button */}
      <button
        aria-label="Open chat"
        onClick={() => setOpen((v) => !v)}
        className="fixed bottom-6 right-6 rounded-full shadow-lg bg-utcTeal text-white w-14 h-14 flex items-center justify-center text-2xl hover:scale-105 transition"
      >
        💬
      </button>

      {/* Chat box */}
      {open && (
        <div className="fixed bottom-24 right-6 w-[min(92vw,420px)] bg-white rounded-xl shadow-2xl border border-slate-200 overflow-hidden">
          <div className="bg-utcBlue text-white px-4 py-3 flex items-center justify-between">
            <div className="font-semibold">Trợ lý Sổ tay Sinh viên</div>
            <button onClick={() => setOpen(false)} className="opacity-80 hover:opacity-100">✕</button>
          </div>
          <div ref={scrollRef} className="max-h-[50vh] overflow-y-auto p-3 space-y-3 bg-slate-50">
            {messages.map((m, idx) => (
              <Message key={idx} role={m.role} content={m.content} imageResults={m.imageResults} onImageClick={handleImageClick} />
            ))}
            {loading && <div className="text-sm text-slate-500 px-2">Đang trả lời…</div>}
          </div>
          <div className="p-3 bg-white border-t">
            <div className="flex items-end gap-2">
              <textarea
                value={input}
                onChange={(e) => setInput(e.target.value)}
                onKeyDown={handleKey}
                placeholder="Nhập câu hỏi của bạn…"
                className="flex-1 resize-none max-h-40 min-h-[44px] rounded-lg border-slate-300 focus:ring-utcTeal focus:border-utcTeal px-3 py-2 text-sm"
              />
              <button
                onClick={sendMessage}
                disabled={loading}
                className="bg-utcTeal text-white px-4 py-2 rounded-lg disabled:opacity-60"
              >
                Gửi
              </button>
            </div>
          </div>
        </div>
      )}
      {/* 👇 COMPONENT MODAL MỚI */}
      {modalImageBase64 && (
        <div 
          className="fixed inset-0 z-50 flex items-center justify-center bg-black bg-opacity-70"
          onClick={() => setModalImageBase64(null)} // Click vào nền để đóng
        >
          <div 
            className="bg-white rounded-lg p-4 max-w-4xl max-h-[90vh] overflow-auto shadow-2xl relative"
            onClick={(e) => e.stopPropagation()} // Ngăn chặn sự kiện click lan truyền để không đóng modal khi click vào ảnh
          >
            <button 
              className="absolute top-2 right-2 text-xl text-gray-700 hover:text-red-500"
              onClick={() => setModalImageBase64(null)}
            >
              ✕
            </button>
            <img 
              src={`data:image/png;base64,${modalImageBase64}`} 
              alt="Trang PDF xem đầy đủ"
              className="max-w-full h-auto block"
            />
          </div>
        </div>
      )}
    </>
  )
}


