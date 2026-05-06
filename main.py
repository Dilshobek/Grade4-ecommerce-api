from fastapi import FastAPI, HTTPException, status, Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel, Field
from fastapi.encoders import jsonable_encoder
from typing import List
from pathlib import Path
import json

app = FastAPI(title="Grade 4 E-commerce API")
security = HTTPBearer()

USERS_FILE = Path("users.json")
PRODUCTS_FILE = Path("products.json")
ORDERS_FILE = Path("orders.json")


def ensure_file(file_path: Path):
    if not file_path.exists():
        file_path.write_text("[]", encoding="utf-8")


def read_data(file_path: Path):
    ensure_file(file_path)
    with open(file_path, "r", encoding="utf-8") as f:
        return json.load(f)


def write_data(file_path: Path, data):
    with open(file_path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


def get_next_id(items):
    if not items:
        return 1
    return max(item["id"] for item in items) + 1


def require_auth(credentials: HTTPAuthorizationCredentials = Depends(security)):
    token = credentials.credentials
    users = read_data(USERS_FILE)

    user = next((u for u in users if u["token"] == token), None)
    if user is None:
        raise HTTPException(status_code=401, detail="Invalid token")

    return user


class RegisterUser(BaseModel):
    username: str = Field(..., min_length=3, max_length=20)
    password: str = Field(..., min_length=4, max_length=30)


class LoginUser(BaseModel):
    username: str
    password: str


class ProductCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=50)
    price: float = Field(..., gt=0)
    stock: int = Field(..., ge=0)


class OrderItem(BaseModel):
    product_id: int
    quantity: int = Field(..., gt=0)


class OrderCreate(BaseModel):
    customer_name: str = Field(..., min_length=2, max_length=50)
    items: List[OrderItem]


@app.get("/")
def root():
    return {"message": "Grade 4 E-commerce API is working"}


@app.post("/register", status_code=status.HTTP_201_CREATED)
def register(user: RegisterUser):
    users = read_data(USERS_FILE)

    existing_user = next((u for u in users if u["username"] == user.username), None)
    if existing_user:
        raise HTTPException(status_code=400, detail="Username already exists")

    new_user = {
        "id": get_next_id(users),
        "username": user.username,
        "password": user.password,
        "token": f"token-{user.username}"
    }

    users.append(new_user)
    write_data(USERS_FILE, users)

    return {
        "message": "User registered successfully",
        "user_id": new_user["id"]
    }


@app.post("/login")
def login(user: LoginUser):
    users = read_data(USERS_FILE)

    existing_user = next(
        (u for u in users if u["username"] == user.username and u["password"] == user.password),
        None
    )

    if existing_user is None:
        raise HTTPException(status_code=401, detail="Invalid username or password")

    return {
        "message": "Login successful",
        "token": existing_user["token"]
    }


@app.get("/products")
def get_products():
    products = read_data(PRODUCTS_FILE)
    return {"products": products}


@app.get("/products/{product_id}")
def get_product(product_id: int):
    products = read_data(PRODUCTS_FILE)
    product = next((p for p in products if p["id"] == product_id), None)

    if product is None:
        raise HTTPException(status_code=404, detail="Product not found")

    return product


@app.post("/products", status_code=status.HTTP_201_CREATED)
def create_product(product: ProductCreate, current_user: dict = Depends(require_auth)):
    products = read_data(PRODUCTS_FILE)

    new_product = {
        "id": get_next_id(products),
        "name": product.name,
        "price": product.price,
        "stock": product.stock
    }

    products.append(new_product)
    write_data(PRODUCTS_FILE, products)

    return {
        "message": "Product created successfully",
        "product": new_product
    }


@app.put("/products/{product_id}")
def update_product(product_id: int, product: ProductCreate, current_user: dict = Depends(require_auth)):
    products = read_data(PRODUCTS_FILE)
    existing_product = next((p for p in products if p["id"] == product_id), None)

    if existing_product is None:
        raise HTTPException(status_code=404, detail="Product not found")

    existing_product["name"] = product.name
    existing_product["price"] = product.price
    existing_product["stock"] = product.stock

    write_data(PRODUCTS_FILE, products)

    return {
        "message": "Product updated successfully",
        "product": existing_product
    }


@app.delete("/products/{product_id}")
def delete_product(product_id: int, current_user: dict = Depends(require_auth)):
    products = read_data(PRODUCTS_FILE)
    product = next((p for p in products if p["id"] == product_id), None)

    if product is None:
        raise HTTPException(status_code=404, detail="Product not found")

    products = [p for p in products if p["id"] != product_id]
    write_data(PRODUCTS_FILE, products)

    return {"message": "Product deleted successfully"}


@app.get("/orders")
def get_orders():
    orders = read_data(ORDERS_FILE)
    return {"orders": orders}


@app.get("/orders/{order_id}")
def get_order(order_id: int):
    orders = read_data(ORDERS_FILE)
    order = next((o for o in orders if o["id"] == order_id), None)

    if order is None:
        raise HTTPException(status_code=404, detail="Order not found")

    return order


@app.post("/orders", status_code=status.HTTP_201_CREATED)
def create_order(order: OrderCreate, current_user: dict = Depends(require_auth)):
    products = read_data(PRODUCTS_FILE)
    orders = read_data(ORDERS_FILE)

    if not order.items:
        raise HTTPException(status_code=400, detail="Order must contain at least one item")

    updated_products = [p.copy() for p in products]
    total_price = 0

    for item in order.items:
        product = next((p for p in updated_products if p["id"] == item.product_id), None)

        if product is None:
            raise HTTPException(status_code=404, detail=f"Product with id {item.product_id} not found")

        if product["stock"] < item.quantity:
            raise HTTPException(status_code=400, detail=f"Not enough stock for product id {item.product_id}")

        total_price += product["price"] * item.quantity
        product["stock"] -= item.quantity

    new_order = {
        "id": get_next_id(orders),
        "customer_name": order.customer_name,
        "items": jsonable_encoder(order.items),
        "total_price": total_price
    }

    orders.append(new_order)

    write_data(PRODUCTS_FILE, updated_products)
    write_data(ORDERS_FILE, orders)

    return {
        "message": "Order created successfully",
        "order": new_order
    }