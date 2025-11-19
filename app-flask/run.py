"""Application entry point."""

from app import create_app

app = create_app()


if __name__ == "__main__":
    # Development server - for production, use: waitress-serve --host=127.0.0.1 --port=5000 run:app
    app.run(debug=True)
