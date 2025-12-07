import React from 'react'

export default function Message({ role, content, imageResults }) {
  const isUser = role === 'user'
  return (
    <div className={`flex ${isUser ? 'justify-end' : 'justify-start'}`}>
      <div
        className={`max-w-[80%] whitespace-pre-wrap px-3 py-2 rounded-2xl text-sm shadow ${
          isUser
            ? 'bg-utcTeal text-white rounded-br-sm'
            : 'bg-white text-slate-800 border border-slate-200 rounded-bl-sm break-words'
        }`}
      >
        {content}
        {imageResults && imageResults.length > 0 && (
          <div className="mt-3 space-y-3">
            {imageResults.map((result, idx) => (
              <div key={idx} className="border border-slate-200 rounded-lg p-2 bg-slate-50">
                <div className="text-xs text-slate-600 mb-2">
                  Trang {result.page + 1} • {result.source}
                </div>
                {result.image_base64 && (
                  <img
                    src={`data:image/png;base64,${result.image_base64}`}
                    alt={`Page ${result.page + 1} from ${result.source}`}
                    className="max-w-full h-auto rounded border border-slate-300 mb-2 cursor-pointer" 
                    onClick={() => {
                      if (onImageClick) {
                        onImageClick(result.image_base64);
                      }
                    }}
                  />
                )}
                {result.relevant_text && (
                  <div className="text-xs text-slate-700 mt-2 p-2 bg-white rounded border border-slate-200">
                    <strong>Đoạn liên quan:</strong>
                    <div className="mt-1">{result.relevant_text.substring(0, 200)}{result.relevant_text.length > 200 ? '...' : ''}</div>
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  )
}



