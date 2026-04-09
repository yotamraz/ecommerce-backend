from flask import Blueprint, request, jsonify
from app import db
from app.models import Product, CartItem, Order, OrderItem

products_bp = Blueprint("products", __name__)
cart_bp = Blueprint("cart", __name__)
orders_bp = Blueprint("orders", __name__)


# ---------------------------------------------------------------------------
# Products
# ---------------------------------------------------------------------------


@products_bp.route("/api/products", methods=["GET"])
def list_products():
    search = request.args.get("search", "").strip()
    query = Product.query
    if search:
        like = f"%{search}%"
        query = query.filter(
            db.or_(
                Product.name.ilike(like),
                Product.description.ilike(like),
                Product.category.ilike(like),
            )
        )
    products = query.all()
    return jsonify([p.to_dict() for p in products])


@products_bp.route("/api/products/<int:product_id>", methods=["GET"])
def get_product(product_id):
    product = db.session.get(Product, product_id)
    if not product:
        return jsonify({"error": "Product not found"}), 404
    return jsonify(product.to_dict())


# ---------------------------------------------------------------------------
# Cart
# ---------------------------------------------------------------------------


@cart_bp.route("/api/cart", methods=["GET"])
def get_cart():
    items = CartItem.query.all()
    return jsonify([item.to_dict() for item in items])


@cart_bp.route("/api/cart", methods=["POST"])
def add_to_cart():
    data = request.get_json(silent=True)
    if not data:
        return jsonify({"error": "Request body is required"}), 400

    product_id = data.get("product_id")
    quantity = data.get("quantity", 1)

    if product_id is None:
        return jsonify({"error": "product_id is required"}), 400
    if not isinstance(product_id, int):
        return jsonify({"error": "product_id must be an integer"}), 400
    if not isinstance(quantity, int) or quantity < 1:
        return jsonify({"error": "quantity must be a positive integer"}), 400

    product = db.session.get(Product, product_id)
    if not product:
        return jsonify({"error": "Product not found"}), 404

    # If the product is already in the cart, check combined quantity
    existing = CartItem.query.filter_by(product_id=product_id).first()
    required = (existing.quantity + quantity) if existing else quantity
    if product.stock < required:
        return jsonify({"error": "Insufficient stock"}), 400

    if existing:
        existing.quantity += quantity
        db.session.commit()
        return jsonify(existing.to_dict()), 200

    cart_item = CartItem(product_id=product_id, quantity=quantity)
    db.session.add(cart_item)
    db.session.commit()
    return jsonify(cart_item.to_dict()), 201


@cart_bp.route("/api/cart/<int:item_id>", methods=["PUT"])
def update_cart_item(item_id):
    cart_item = db.session.get(CartItem, item_id)
    if not cart_item:
        return jsonify({"error": "Cart item not found"}), 404

    data = request.get_json(silent=True)
    if not data:
        return jsonify({"error": "Request body is required"}), 400

    quantity = data.get("quantity")
    if quantity is None:
        return jsonify({"error": "quantity is required"}), 400
    if not isinstance(quantity, int) or quantity < 1:
        return jsonify({"error": "quantity must be a positive integer"}), 400

    product = db.session.get(Product, cart_item.product_id)
    if not product:
        return jsonify({"error": "Product no longer exists"}), 404
    if product.stock < quantity:
        return jsonify({"error": "Insufficient stock"}), 400

    cart_item.quantity = quantity
    db.session.commit()
    return jsonify(cart_item.to_dict()), 200


@cart_bp.route("/api/cart/<int:item_id>", methods=["DELETE"])
def remove_from_cart(item_id):
    cart_item = db.session.get(CartItem, item_id)
    if not cart_item:
        return jsonify({"error": "Cart item not found"}), 404

    db.session.delete(cart_item)
    db.session.commit()
    return jsonify({"message": "Item removed from cart"}), 200


# ---------------------------------------------------------------------------
# Orders
# ---------------------------------------------------------------------------


@orders_bp.route("/api/orders", methods=["POST"])
def place_order():
    cart_items = CartItem.query.all()
    if not cart_items:
        return jsonify({"error": "Cart is empty"}), 400

    total = 0.0
    order_items = []

    for ci in cart_items:
        product = db.session.get(Product, ci.product_id)
        if not product:
            db.session.rollback()
            return jsonify({"error": f"Product id {ci.product_id} not found"}), 404
        if product.stock < ci.quantity:
            db.session.rollback()
            return (
                jsonify(
                    {"error": f"Insufficient stock for '{product.name}'"}
                ),
                400,
            )

        line_total = product.price * ci.quantity
        total += line_total

        order_items.append(
            OrderItem(
                product_id=product.id,
                quantity=ci.quantity,
                price_at_purchase=product.price,
            )
        )
        product.stock -= ci.quantity

    order = Order(total=round(total, 2), items=order_items)
    db.session.add(order)

    # Clear the cart
    for ci in cart_items:
        db.session.delete(ci)

    db.session.commit()
    return jsonify(order.to_dict(include_items=True)), 201


@orders_bp.route("/api/orders", methods=["GET"])
def list_orders():
    orders = Order.query.order_by(Order.created_at.desc()).all()
    return jsonify([o.to_dict() for o in orders])


@orders_bp.route("/api/orders/<int:order_id>", methods=["GET"])
def get_order(order_id):
    order = db.session.get(Order, order_id)
    if not order:
        return jsonify({"error": "Order not found"}), 404
    return jsonify(order.to_dict(include_items=True))
