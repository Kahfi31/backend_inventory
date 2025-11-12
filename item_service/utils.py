from passlib.context import CryptContext
import re

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

def get_password_hash(password: str) -> str:
    return pwd_context.hash(password)

def generate_sku(name: str, category: str = None) -> str:
    clean_name = re.sub(r'[^a-zA-Z0-9]', '', name.upper())[:4]
    clean_category = re.sub(r'[^a-zA-Z0-9]', '', category.upper())[:2] if category else "GN"
    sku = f"{clean_category}{clean_name}"
    return sku
