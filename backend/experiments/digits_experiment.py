import json
import sys
import time
from sklearn.datasets import load_digits
from sklearn.model_selection import train_test_split
from sklearn.neural_network import MLPClassifier

def read_config(args):
    """Accepts either one JSON text, or simple name=value pairs."""
    config = {}
    for arg in args:
        if arg.strip().startswith("{"):
            config.update(json.loads(arg))
        elif "=" in arg:
            key, value = arg.split("=", 1)
            config[key.strip()] = json.loads(value)
    return config

config = read_config(sys.argv[1:])
learning_rate = config.get("learning_rate", 0.001)
hidden_size = config.get("hidden_size", 64)
epochs = config.get("epochs", 50)
seed = config.get("seed", 42)

X, y = load_digits(return_X_y=True)
X = X / 16.0
X_train, X_test, y_train, y_test = train_test_split(
    X, y, test_size=0.2, random_state=seed
)

model = MLPClassifier(
    hidden_layer_sizes=(hidden_size,),
    learning_rate_init=learning_rate,
    max_iter=epochs,
    random_state=seed,
)

start = time.time()
model.fit(X_train, y_train)
seconds = time.time() - start

print(json.dumps({
    "train_accuracy": round(model.score(X_train, y_train), 4),
    "test_accuracy": round(model.score(X_test, y_test), 4),
    "train_seconds": round(seconds, 2),
}))