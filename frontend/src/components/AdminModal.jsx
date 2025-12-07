import React, { useState } from 'react';
import axios from 'axios';

const API_BASE = import.meta.env.VITE_API_BASE || 'http://localhost:8000';

export default function AdminModal({ isOpen, onClose }) {
  const [token, setToken] = useState(localStorage.getItem('admin_token') || '');
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [file, setFile] = useState(null);
  const [status, setStatus] = useState('');

  if (!isOpen) return null;

  // Xử lý Đăng nhập
  const handleLogin = async () => {
    try {
      const formData = new FormData();
      formData.append('username', username);
      formData.append('password', password);
      
      const res = await axios.post(`${API_BASE}/token`, formData);
      const newToken = res.data.access_token;
      
      setToken(newToken);
      localStorage.setItem('admin_token', newToken); // Lưu token vào trình duyệt
      setStatus('Đăng nhập thành công!');
    } catch (e) {
      setStatus('Sai tài khoản hoặc mật khẩu');
    }
  };

  // Xử lý Upload file
  const handleUpload = async () => {
    if (!file) return;
    setStatus('Đang tải lên và xử lý...');
    
    try {
      const formData = new FormData();
      formData.append('file', file);

      await axios.post(`${API_BASE}/upload-pdf`, formData, {
        headers: {
          'Authorization': `Bearer ${token}`, // Gửi kèm Token để chứng minh là Admin
          'Content-Type': 'multipart/form-data'
        }
      });
      setStatus(`Đã học xong file: ${file.name}`);
      setFile(null);
    } catch (e) {
      if (e.response && e.response.status === 401) {
          setStatus('Phiên đăng nhập hết hạn. Vui lòng đăng nhập lại.');
          setToken('');
          localStorage.removeItem('admin_token');
      } else {
          setStatus('Lỗi khi tải file lên.');
      }
    }
  };

  const handleLogout = () => {
      setToken('');
      localStorage.removeItem('admin_token');
      setStatus('');
  }

  return (
    <div className="fixed inset-0 bg-black/50 z-50 flex items-center justify-center p-4">
      <div className="bg-white rounded-xl shadow-2xl p-6 w-full max-w-md relative">
        <button onClick={onClose} className="absolute top-2 right-2 text-gray-500 hover:text-black">✕</button>
        <h2 className="text-xl font-bold mb-4 text-utcBlue">Quản trị viên</h2>
        
        {!token ? (
          // Giao diện chưa đăng nhập
          <div className="space-y-3">
            <input 
              className="w-full border p-2 rounded" 
              placeholder="Tên đăng nhập" 
              value={username} onChange={e => setUsername(e.target.value)} 
            />
            <input 
              className="w-full border p-2 rounded" 
              type="password" 
              placeholder="Mật khẩu" 
              value={password} onChange={e => setPassword(e.target.value)} 
            />
            <button 
              className="w-full bg-utcTeal text-white p-2 rounded hover:bg-teal-700 font-semibold"
              onClick={handleLogin}
            >
              Đăng nhập
            </button>
          </div>
        ) : (
          // Giao diện đã đăng nhập (Upload)
          <div className="space-y-4">
            <div className="p-3 bg-green-50 text-green-700 rounded text-sm border border-green-200">
              ✓ Đang đăng nhập quyền Admin
            </div>
            
            <div className="border-2 border-dashed border-gray-300 rounded-lg p-6 text-center hover:bg-slate-50 transition">
                <input 
                    type="file" 
                    accept=".pdf"
                    onChange={e => setFile(e.target.files[0])}
                    className="block w-full text-sm text-slate-500 file:mr-4 file:py-2 file:px-4 file:rounded-full file:border-0 file:text-sm file:font-semibold file:bg-utcTeal/10 file:text-utcTeal hover:file:bg-utcTeal/20 cursor-pointer"
                />
            </div>
            
            <button 
              className="w-full bg-utcBlue text-white p-2 rounded disabled:opacity-50 font-semibold shadow"
              onClick={handleUpload}
              disabled={!file}
            >
              Upload & Re-train AI
            </button>
            
            <button onClick={handleLogout} className="text-sm text-red-500 underline w-full text-center hover:text-red-700">
              Đăng xuất
            </button>
          </div>
        )}
        
        {status && <p className="mt-4 text-center text-sm font-medium text-slate-600 animate-pulse">{status}</p>}
      </div>
    </div>
  );
}