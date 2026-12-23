import random


def add(x, y):
    return x + y


def subtract(x, y):
    return x - y


def multiply(x, y):
    return x * y


def divide(x, y):
    if y == 0:
        raise ValueError("Cannot divide by zero")
    return x / y

def generate_lottery_numbers():
    """Totally unrelated to calculator functionality."""
    return [random.randint(1, 50) for _ in range(6)]