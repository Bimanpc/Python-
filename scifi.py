import tkinter as tk
import math

class SciCalc(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Scientific Calculator")
        self.geometry("420x560")
        self.resizable(False, False)
        self.expression = ""
        self._build_ui()

    def _build_ui(self):
        # Display
        self.display = tk.Entry(self, font=("Consolas", 22), bd=5,
                                relief=tk.FLAT, justify="right",
                                bg="#1e1e2e", fg="#ffffff")
        self.display.pack(fill="both", padx=10, pady=(10, 5), ipady=10)

        self.history = tk.Label(self, text="", anchor="e", font=("Consolas", 11),
                                bg="#1e1e2e", fg="#888888")
        self.history.pack(fill="x", padx=14)

        btn_frame = tk.Frame(self)
        btn_frame.pack(fill="both", expand=True, padx=10, pady=10)

        buttons = [
            ["sin", "cos", "tan", "√", "^"],
            ["asin", "acos", "atan", "(", ")"],
            ["log", "ln", "π", "e", "!"],
            ["7", "8", "9", "÷", "C"],
            ["4", "5", "6", "×", "⌫"],
            ["1", "2", "3", "−", "%"],
            ["0", ".", "+", "=", ""],
        ]

        for r, row in enumerate(buttons):
            btn_frame.columnconfigure(r, weight=1)
            btn_frame.rowconfigure(r, weight=1)
            for c, text in enumerate(row):
                if text == "":
                    continue
                color = "#6d4aff" if text == "=" else "#2b2b3d"
                fg = "#ffffff"
                b = tk.Button(btn_frame, text=text, font=("Arial", 14, "bold"),
                              bd=0, bg=color, fg=fg, activebackground="#4b38a8",
                              activeforeground="#ffffff",
                              command=lambda t=text: self.on_click(t))
                b.grid(row=r, column=c, sticky="nsew", padx=3, pady=3)

        self.bind("<Return>", lambda e: self.evaluate())
        self.bind("<BackSpace>", lambda e: self.backspace())

    # ---------- Actions ----------
    def on_click(self, char):
        actions = {"=": self.evaluate, "C": self.clear, "⌫": self.backspace,
                   "√": lambda: self.insert("sqrt("),
                   "π": lambda: self.insert("pi"), "e": lambda: self.insert("e"),
                   "^": lambda: self.insert("**"), "÷": lambda: self.insert("/"),
                   "×": lambda: self.insert("*"), "−": lambda: self.insert("-")}
        act = actions.get(char)
        if act:
            act()
        else:
            self.insert(char + ("(" if char in ("sin", "cos", "tan", "asin",
                                               "acos", "atan", "log", "ln") else ""))

    def insert(self, s):
        self.expression += s
        self._refresh()

    def clear(self):
        self.expression = ""
        self._refresh()

    def backspace(self):
        self.expression = self.expression[:-1]
        self._refresh()

    def evaluate(self):
        try:
            result = eval(self._translate(self.expression),
                          {"__builtins__": {}},
                          {"sin": math.sin, "cos": math.cos, "tan": math.tan,
                           "asin": math.asin, "acos": math.acos, "atan": math.atan,
                           "log": math.log10, "ln": math.log, "sqrt": math.sqrt,
                           "pi": math.pi, "e": math.e,
                           "fact": math.factorial})
            result = round(result, 10)
            self.history.config(text=f"{self.expression} =")
            self.expression = str(result)
            self._refresh()
        except Exception:
            self.display.delete(0, tk.END)
            self.display.insert(0, "Error")

    def _translate(self, expr):
        # Convert factorial notation: n! -> fact(n)
        while "!" in expr:
            i = expr.index("!")
            start = i - 1
            while start >= 0 and (expr[start].isdigit() or expr[start] == "."):
                start -= 1
            expr = expr[:start + 1] + f"fact({expr[start + 1:i]})" + expr[i + 1:]
        # Percent as x/100
        expr = expr.replace("%", "/100")
        return expr

    def _refresh(self):
        self.display.delete(0, tk.END)
        self.display.insert(0, self.expression)

if __name__ == "__main__":
    SciCalc().mainloop()
