from flask import Flask

app = Flask(__name__)

BUTTON = '<button style="background:grey; color:white; padding:20px; font-size:24px">Sign up</button>'


@app.route("/")
def home():
    return f"""
        <h1>My Website</h1>
        <form action="/signup" method="post">{BUTTON}</form>
    """


@app.route("/signup", methods=["POST"])
def signup():
    return '<h1>🎉 Thanks for signing up!</h1><p><a href="/">← Back</a></p>'


if __name__ == "__main__":
    app.run(port=5001)
