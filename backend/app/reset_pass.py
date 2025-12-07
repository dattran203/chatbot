from passlib.context import CryptContext

# Cấu hình
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

# 1. Mật khẩu bạn muốn dùng
password_input = "admin123"

# 2. Tạo mã Hash
hashed = pwd_context.hash(password_input)

print("\n---------------------------------------------------")
print("COPY DÒNG DƯỚI ĐÂY VÀO FILE auth.py:")
print(f'ADMIN_HASH = "{hashed}"')
print("---------------------------------------------------\n")