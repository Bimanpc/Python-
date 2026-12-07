import ast
import operator
import tkinter as tk


_BINARY_OPERATORS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}
_UNARY_OPERATORS = {ast.UAdd: operator.pos, ast.USub: operator.neg}


def calculate(expression):
    """Evaluate arithmetic only; no names, function calls, or other Python code."""
    def evaluate(node):
        if isinstance(node, ast.Expression):
            return evaluate(node.body)
        if isinstance(node, ast.Constant) and type(node.value) in (int, float):
            return node.value
        if isinstance(node, ast.BinOp) and type(node.op) in _BINARY_OPERATORS:
            return _BINARY_OPERATORS[type(node.op)](
                evaluate(node.left), evaluate(node.right)
            )
        if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY_OPERATORS:
            return _UNARY_OPERATORS[type(node.op)](evaluate(node.operand))
        raise ValueError("Invalid expression")

    return evaluate(ast.parse(expression, mode="eval"))


class Calculator:
    def __init__(self, root):
        self.root = root
        root.title("Calculator")
        root.resizable(False, False)

        self.display = tk.Entry(
            root, font=("Arial", 24), justify="right", borderwidth=8,
            relief="ridge", state="readonly",
        )
        self.display.grid(row=0, column=0, columnspan=4, sticky="nsew", padx=8, pady=8)
        self._set_display("")

        buttons = [
            ("C", 1, 0), ("(", 1, 1), (")", 1, 2), ("÷", 1, 3),
            ("7", 2, 0), ("8", 2, 1), ("9", 2, 2), ("×", 2, 3),
            ("4", 3, 0), ("5", 3, 1), ("6", 3, 2), ("−", 3, 3),
            ("1", 4, 0), ("2", 4, 1), ("3", 4, 2), ("+", 4, 3),
            ("±", 5, 0), ("0", 5, 1), (".", 5, 2), ("=", 5, 3),
        ]
        for label, row, column in buttons:
            tk.Button(
                root, text=label, font=("Arial", 18), width=4, height=2,
                command=lambda value=label: self.press(value),
            ).grid(row=row, column=column, sticky="nsew", padx=3, pady=3)

        root.bind("<Key>", self.on_key)

    def _set_display(self, text):
        self.display.configure(state="normal")
        self.display.delete(0, tk.END)
        self.display.insert(0, text)
        self.display.configure(state="readonly")

    def press(self, key):
        current = self.display.get()
        if key == "C":
            self._set_display("")
        elif key == "=":
            try:
                result = calculate(current.replace("×", "*").replace("÷", "/").replace("−", "-"))
                self._set_display(str(result))
            except (SyntaxError, ValueError, TypeError, ZeroDivisionError, OverflowError):
                self._set_display("Error")
        elif key == "±":
            if current and current != "Error":
                self._set_display(f"-({current})")
        elif key == ".":
            self._set_display(current + ".")
        else:
            if current == "Error":
                current = ""
            self._set_display(current + key)

    def on_key(self, event):
        if event.char in "0123456789.+-*/()%":
            self._set_display(self.display.get() + event.char)
        elif event.keysym in ("Return", "KP_Enter"):
            self.press("=")
        elif event.keysym == "BackSpace":
            self._set_display(self.display.get()[:-1])
        elif event.keysym == "Escape":
            self.press("C")


if __name__ == "__main__":
    window = tk.Tk()
    Calculator(window)
    window.mainloop()
