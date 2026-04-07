def fibonacci_iterative(n):
    a, b = 0, 1
    sequence = []
    for _ in range(n):
        sequence.append(a)
        a, b = b, a + b  # Update values using tuple unpacking
    return sequence[-1]

print(f"{fibonacci_iterative(100):,}") 

