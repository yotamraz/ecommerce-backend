from app import create_app, db
from app.seed import seed_products

app = create_app()

with app.app_context():
    db.create_all()
    seed_products()

if __name__ == "__main__":
    app.run(debug=True, port=5000)
