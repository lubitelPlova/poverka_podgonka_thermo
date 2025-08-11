import tkinter as tk
from tkinter import ttk, messagebox, scrolledtext, filedialog
import serial
import serial.tools.list_ports
import threading
import time
from datetime import datetime
import matplotlib.pyplot as plt
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
import numpy as np
from scipy.interpolate import interp1d
import csv

class TemperatureMeterApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Цифровой термометр")
        # Увеличиваем размер окна для размещения нового интерфейса
        self.root.geometry("1050x750")
        # Переменные
        self.serial_port = None
        self.is_reading = False
        self.temperature_data = []
        self.calibration_points = []  # [(temp, coef), ...]
        self.measurement_type = tk.StringVar(value="surface")  # surface, body, room
        self.reference_temperature = None # Эталонная температура
        self.setup_ui()
        self.update_port_list()

    def setup_ui(self):
        # Главный фрейм
        main_frame = ttk.Frame(self.root, padding="10")
        main_frame.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))
        # Настройка весов для растягивания
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(0, weight=1)
        main_frame.columnconfigure(1, weight=1)
        main_frame.rowconfigure(2, weight=1)

        # Панель управления COM-портом
        port_frame = ttk.LabelFrame(main_frame, text="COM-порт", padding="5")
        port_frame.grid(row=0, column=0, columnspan=2, sticky=(tk.W, tk.E), pady=(0, 10))
        ttk.Label(port_frame, text="Порт:").grid(row=0, column=0, sticky=tk.W)
        self.port_combo = ttk.Combobox(port_frame, width=15)
        self.port_combo.grid(row=0, column=1, padx=(5, 10))
        self.refresh_btn = ttk.Button(port_frame, text="Обновить", command=self.update_port_list)
        self.refresh_btn.grid(row=0, column=2, padx=(0, 10))
        self.connect_btn = ttk.Button(port_frame, text="Подключить", command=self.toggle_connection)
        self.connect_btn.grid(row=0, column=3)
        

        # Тип измерения
        measurement_frame = ttk.LabelFrame(main_frame, text="Тип измерения", padding="5")
        measurement_frame.grid(row=1, column=0, columnspan=2, sticky=(tk.W, tk.E), pady=(0, 10))
        # Радиокнопки для выбора типа измерения
        ttk.Radiobutton(measurement_frame, text="Поверхность", variable=self.measurement_type, value="surface").grid(row=0, column=0, padx=(0, 20))
        ttk.Radiobutton(measurement_frame, text="Тело", variable=self.measurement_type, value="body").grid(row=0, column=1, padx=(0, 20))
        ttk.Radiobutton(measurement_frame, text="Комната", variable=self.measurement_type, value="room").grid(row=0, column=2)

        # --- Эталонная температура ---
        reference_frame = ttk.Frame(measurement_frame)
        reference_frame.grid(row=0, column=3, padx=(20, 0))
        ttk.Label(reference_frame, text="Эталон (°C):").grid(row=0, column=0, sticky=tk.W)
        self.reference_entry = ttk.Entry(reference_frame, width=10)
        self.reference_entry.grid(row=0, column=1, padx=(5, 5))
        self.set_reference_btn = ttk.Button(reference_frame, text="Установить", command=self.set_reference_temperature)
        self.set_reference_btn.grid(row=0, column=2)

        # Команда и отправка
        cmd_frame = ttk.LabelFrame(main_frame, text="Команда (HEX)", padding="5")
        cmd_frame.grid(row=2, column=0, columnspan=2, sticky=(tk.W, tk.E), pady=(0, 10))
        ttk.Label(cmd_frame, text="Команда HEX:").grid(row=0, column=0, sticky=tk.W)
        self.command_entry = ttk.Entry(cmd_frame, width=30)
        self.command_entry.grid(row=0, column=1, padx=(5, 10))
        self.command_entry.insert(0, "F5 10 00 00 FF")  # Пример команды
        self.send_btn = ttk.Button(cmd_frame, text="Отправить", command=self.send_command, state=tk.DISABLED)
        self.send_btn.grid(row=0, column=2)
        # self.cmd_hint = scrolledtext.ScrolledText(cmd_frame, text = "Подсказка по командам (HEX)", padding='5')
        # self.cmd_hint.grid(row=0, column=3, sticky=(tk.W, tk.E, tk.N, tk.S))
        # self.cmd_hint.insert()

        # Основная рабочая область - две колонки
        # Левая колонка - результаты и история
        left_frame = ttk.Frame(main_frame)
        left_frame.grid(row=3, column=0, sticky=(tk.W, tk.E, tk.N, tk.S), padx=(0, 5))
        left_frame.columnconfigure(0, weight=1)
        left_frame.rowconfigure(1, weight=1) # Для results_frame
        left_frame.rowconfigure(3, weight=1) # Для history_frame

        # Результаты измерений
        result_frame = ttk.LabelFrame(left_frame, text="Результаты", padding="5")
        result_frame.grid(row=0, column=0, rowspan=2, sticky=(tk.W, tk.E, tk.N, tk.S), pady=(0, 10))
        result_frame.columnconfigure(0, weight=1)
        result_frame.rowconfigure(0, weight=1)
        self.result_text = scrolledtext.ScrolledText(result_frame, height=8, width=50)
        self.result_text.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))
        # --- Добавленные кнопки очистки ---
        self.clear_port_interface_btn = ttk.Button(result_frame, text="Очистить историю", command=self.clear_port_interface)
        self.clear_port_interface_btn.grid(row=1, column=0, padx=(10, 0))

        # История измерений
        history_frame = ttk.LabelFrame(left_frame, text="История измерений", padding="5")
        history_frame.grid(row=2, column=0, rowspan=2, sticky=(tk.W, tk.E, tk.N, tk.S), pady=(0, 10))
        history_frame.columnconfigure(0, weight=1)
        history_frame.rowconfigure(0, weight=1)
        self.history_text = scrolledtext.ScrolledText(history_frame, height=6, width=50)
        self.history_text.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))
        # --- Добавленная кнопка очистки истории ---
        history_btn_frame = ttk.Frame(history_frame)
        history_btn_frame.grid(row=1, column=0, pady=(5, 0))
        self.clear_history_btn = ttk.Button(history_btn_frame, text="Очистить историю", command=self.clear_history)
        self.clear_history_btn.pack(side=tk.LEFT, padx=(0, 5))
        self.export_history_btn = ttk.Button(history_btn_frame, text="Экспорт истории", command=self.export_history)
        self.export_history_btn.pack(side=tk.LEFT, padx=(0, 5))
        self.import_history_btn = ttk.Button(history_btn_frame, text="Импорт истории", command=self.import_history)
        self.import_history_btn.pack(side=tk.LEFT)

        # Правая колонка - калибровка
        right_frame = ttk.Frame(main_frame)
        right_frame.grid(row=3, column=1, sticky=(tk.W, tk.E, tk.N, tk.S), padx=(5, 0))
        right_frame.columnconfigure(0, weight=1)
        right_frame.rowconfigure(1, weight=1) # Для списка точек

        # Калибровка - добавление точек
        cal_add_frame = ttk.LabelFrame(right_frame, text="Добавить точку калибровки", padding="5")
        cal_add_frame.grid(row=0, column=0, sticky=(tk.W, tk.E), pady=(0, 10))
        cal_add_frame.columnconfigure((1, 3), weight=1)
        ttk.Label(cal_add_frame, text="Температура:").grid(row=0, column=0, sticky=tk.W)
        self.temp_entry = ttk.Entry(cal_add_frame, width=10)
        self.temp_entry.grid(row=0, column=1, padx=(5, 10), sticky=tk.W)
        ttk.Label(cal_add_frame, text="Коэффициент:").grid(row=0, column=2, sticky=tk.W)
        self.coef_entry = ttk.Entry(cal_add_frame, width=10)
        self.coef_entry.grid(row=0, column=3, padx=(5, 10), sticky=tk.W)
        self.add_point_btn = ttk.Button(cal_add_frame, text="Добавить точку", command=self.add_calibration_point)
        self.add_point_btn.grid(row=0, column=4)

        # Калибровка - список точек
        cal_points_frame = ttk.LabelFrame(right_frame, text="Точки калибровки", padding="5")
        cal_points_frame.grid(row=1, column=0, sticky=(tk.W, tk.E, tk.N, tk.S), pady=(0, 10))
        cal_points_frame.columnconfigure(0, weight=1)
        cal_points_frame.rowconfigure(0, weight=1)
        # Создаем Treeview для отображения точек
        columns = ('temp', 'coef')
        self.points_tree = ttk.Treeview(cal_points_frame, columns=columns, show='headings', height=8)
        self.points_tree.heading('temp', text='Температура (°C)')
        self.points_tree.heading('coef', text='Коэффициент')
        self.points_tree.column('temp', width=100)
        self.points_tree.column('coef', width=100)
        # Добавляем скроллбары
        points_scroll_y = ttk.Scrollbar(cal_points_frame, orient=tk.VERTICAL, command=self.points_tree.yview)
        points_scroll_x = ttk.Scrollbar(cal_points_frame, orient=tk.HORIZONTAL, command=self.points_tree.xview)
        self.points_tree.configure(yscrollcommand=points_scroll_y.set, xscrollcommand=points_scroll_x.set)
        # Размещаем Treeview и скроллбары
        self.points_tree.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))
        points_scroll_y.grid(row=0, column=1, sticky=(tk.N, tk.S))
        points_scroll_x.grid(row=1, column=0, sticky=(tk.W, tk.E))
        # Кнопки управления точками
        points_btn_frame = ttk.Frame(cal_points_frame)
        points_btn_frame.grid(row=2, column=0, columnspan=2, pady=(5, 0))
        self.edit_point_btn = ttk.Button(points_btn_frame, text="Редактировать", command=self.edit_calibration_point, state=tk.DISABLED)
        self.edit_point_btn.pack(side=tk.LEFT, padx=(0, 5))
        self.delete_point_btn = ttk.Button(points_btn_frame, text="Удалить", command=self.delete_calibration_point, state=tk.DISABLED)
        self.delete_point_btn.pack(side=tk.LEFT, padx=(0, 5))
        self.plot_btn = ttk.Button(points_btn_frame, text="Построить график", command=self.plot_calibration)
        self.plot_btn.pack(side=tk.LEFT, padx=(0, 5))
        # Кнопки экспорта/импорта точек калибровки
        self.export_points_btn = ttk.Button(points_btn_frame, text="Экспорт точек", command=self.export_calibration_points)
        self.export_points_btn.pack(side=tk.LEFT, padx=(0, 5))
        self.import_points_btn = ttk.Button(points_btn_frame, text="Импорт точек", command=self.import_calibration_points)
        self.import_points_btn.pack(side=tk.LEFT)
        # Привязываем событие выбора строки в Treeview
        self.points_tree.bind('<<TreeviewSelect>>', self.on_point_select)

    def update_port_list(self):
        ports = [port.device for port in serial.tools.list_ports.comports()]
        self.port_combo['values'] = ports
        if ports:
            self.port_combo.set(ports[0])

    def toggle_connection(self):
        if self.serial_port and self.serial_port.is_open:
            self.disconnect()
        else:
            self.connect()

    def connect(self):
        try:
            port = self.port_combo.get()
            if not port:
                messagebox.showerror("Ошибка", "Выберите COM-порт")
                return
            self.serial_port = serial.Serial(
                port,
                baudrate=2400,
                bytesize=serial.EIGHTBITS,
                parity=serial.PARITY_NONE,
                stopbits=serial.STOPBITS_ONE,
                timeout=2
            )
            self.connect_btn.config(text="Отключить")
            self.send_btn.config(state=tk.NORMAL)
            self.result_text.insert(tk.END, f"Подключено к {port}\n")
            self.result_text.see(tk.END) # Прокрутка вниз
        except Exception as e:
            messagebox.showerror("Ошибка", f"Не удалось подключиться: {str(e)}")

    def disconnect(self):
        if self.serial_port and self.serial_port.is_open:
            self.serial_port.close()
            self.serial_port = None
            self.connect_btn.config(text="Подключить")
            self.send_btn.config(state=tk.DISABLED)
            self.result_text.insert(tk.END, "Отключено\n")
            self.result_text.see(tk.END) # Прокрутка вниз

    # --- Новая функция очистки интерфейса общения с COM-портом ---
    def clear_port_interface(self):
        self.result_text.delete(1.0, tk.END)

    # --- Новая функция установки эталонной температуры ---
    def set_reference_temperature(self):
        try:
            ref_temp_str = self.reference_entry.get()
            if ref_temp_str:
                self.reference_temperature = float(ref_temp_str)
                self.result_text.insert(tk.END, f"Эталонная температура установлена: {self.reference_temperature:.2f}°C\n")
            else:
                self.reference_temperature = None
                self.result_text.insert(tk.END, "Эталонная температура сброшена.\n")
            self.result_text.see(tk.END)
        except ValueError:
            messagebox.showerror("Ошибка", "Введите корректное числовое значение для эталонной температуры.")
            self.reference_temperature = None


    def send_command(self):
        if not self.serial_port or not self.serial_port.is_open:
            messagebox.showerror("Ошибка", "Нет подключения к порту")
            return
        try:
            # Преобразуем HEX строку в байты
            hex_string = self.command_entry.get().replace(' ', '')
            command_bytes = bytes.fromhex(hex_string)
            # Отправляем команду (два раза, как в оригинале)
            command_with_terminator = command_bytes
            self.serial_port.write(command_with_terminator)
            self.serial_port.write(command_with_terminator)
            self.result_text.insert(tk.END, f"Отправлено HEX: {self.command_entry.get()}\n")
            self.result_text.insert(tk.END, f"Байты: {command_with_terminator.hex().upper()}\n")
            # Читаем ответ до получения 0xFF
            response_bytes = self.read_response_with_terminator()
            if response_bytes:
                self.result_text.insert(tk.END, f"Получено HEX: {response_bytes[:-1].hex().upper()} (без терминатора)\n")
                self.result_text.insert(tk.END, f"Полный ответ: {response_bytes.hex().upper()}\n")
                # Обработка температуры
                self.process_temperature_response(response_bytes)
            else:
                self.result_text.insert(tk.END, "Таймаут: ответ не получен\n")
            self.result_text.see(tk.END)
        except ValueError as e:
            self.result_text.insert(tk.END, f"Ошибка формата HEX: {str(e)}\n")
            self.result_text.see(tk.END)
        except Exception as e:
            self.result_text.insert(tk.END, f"Ошибка отправки: {str(e)}\n")
            self.result_text.see(tk.END)

    def read_response_with_terminator(self):
        """Читает ответ до получения байта 0xFF"""
        response = bytearray()
        start_time = time.time()
        timeout = 2.0  # секунды
        while time.time() - start_time < timeout:
            if self.serial_port.in_waiting > 0:
                byte = self.serial_port.read(1)
                if byte:
                    response.extend(byte)
                    if byte[0] == 0xFF:  # Найден терминатор
                        return bytes(response)
            time.sleep(0.01)  # Небольшая задержка
        return None  # Таймаут

    def process_temperature_response(self, response_bytes):
        """Обработка ответа от термометра"""
        try:
            # Убираем терминатор 0xFF
            data_bytes = response_bytes[:-1] if response_bytes and response_bytes[-1] == 0xFF else response_bytes
            # Определяем, какие байты использовать в зависимости от типа измерения
            print(data_bytes)
            measurement_type = self.measurement_type.get()
            if len(data_bytes) >= 9: # Проверяем минимальную длину
                # Выбор байтов в зависимости от типа измерения
                # if measurement_type == "surface":
                #     # Для поверхности используем байты 2-3 (индексы 2,3)
                #     temp_raw_value = int.from_bytes(data_bytes[3:5], byteorder='little')
                # elif measurement_type == "body":
                #     # Для тела используем байты 4-5 (индексы 4,5)
                #     temp_raw_value = int.from_bytes(data_bytes[5:7], byteorder='little')
                # elif measurement_type == "room":
                #     # Для комнаты используем байты 6-7 (индексы 6,7)
                #     temp_raw_value = int.from_bytes(data_bytes[7:9], byteorder='little')
                # else:
                #     print('error')
                #     return # Выход из функции в случае ошибки
                temp_raw_value = int.from_bytes(data_bytes[3:5], byteorder='little')
                temp_raw_value2 = int.from_bytes(data_bytes[5:7], byteorder='little')

                # Преобразуем в температуру (пример - адаптируйте под ваше устройство)
                temp_raw = temp_raw_value / 10.0  # Например, деление на 10 для получения градусов
                # Получаем коэффициент коррекции
                # correction_coef = self.get_correction_coefficient(temp_raw)
                # temp_corrected = temp_raw + correction_coef
                temp_corrected = temp_raw_value2 / 10.0

                # --- Расчет погрешности ---
                error_message = ""
                if self.reference_temperature is not None:
                    error = temp_corrected - self.reference_temperature
                    error_message = f" | Погрешность: {error:+.2f}°C"

                # Добавляем в историю
                timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                history_entry = f"{timestamp} | {temp_raw:.2f}°C | {temp_corrected:.2f}°C | {measurement_type}{error_message}\n"
                self.history_text.insert(tk.END, history_entry)
                self.history_text.see(tk.END)

                # Сохраняем данные (включая погрешность, если есть)
                data_record = {
                    'timestamp': timestamp,
                    'raw': temp_raw,
                    'corrected': temp_corrected,
                    'type': measurement_type
                }
                if self.reference_temperature is not None:
                    data_record['error'] = error
                    data_record['reference'] = self.reference_temperature

                self.temperature_data.append(data_record)

                self.result_text.insert(tk.END, f"Тип измерения: {measurement_type}\n")
                self.result_text.insert(tk.END, f"Температура: {temp_raw:.2f}°C (без коррекции)\n")
                self.result_text.insert(tk.END, f"Температура: {temp_corrected:.2f}°C (с коррекцией)\n")
                if self.reference_temperature is not None:
                    self.result_text.insert(tk.END, f"Эталон: {self.reference_temperature:.2f}°C | Погрешность: {error:+.2f}°C\n")
            else:
                self.result_text.insert(tk.END, f"Недостаточно данных в ответе\n")
        except Exception as e:
            self.result_text.insert(tk.END, f"Ошибка обработки ответа: {str(e)}\n")
        self.result_text.see(tk.END)

    def add_calibration_point(self):
        try:
            temp = float(self.temp_entry.get())
            coef = float(self.coef_entry.get())
            self.calibration_points.append((temp, coef))
            # Добавляем точку в Treeview
            self.points_tree.insert('', tk.END, values=(f"{temp:.2f}", f"{coef:.4f}"))
            self.result_text.insert(tk.END, f"Добавлена точка калибровки: {temp}°C -> {coef}\n")
            self.result_text.see(tk.END)
            # Очищаем поля ввода
            self.temp_entry.delete(0, tk.END)
            self.coef_entry.delete(0, tk.END)
        except ValueError:
            messagebox.showerror("Ошибка", "Введите корректные числовые значения")

    def on_point_select(self, event):
        """Обработчик выбора точки в списке"""
        selection = self.points_tree.selection()
        if selection:
            self.edit_point_btn.config(state=tk.NORMAL)
            self.delete_point_btn.config(state=tk.NORMAL)
        else:
            self.edit_point_btn.config(state=tk.DISABLED)
            self.delete_point_btn.config(state=tk.DISABLED)

    def edit_calibration_point(self):
        """Редактирование выбранной точки калибровки"""
        selection = self.points_tree.selection()
        if not selection:
            return
        # Получаем индекс выбранной строки
        item = selection[0]
        index = self.points_tree.index(item)
        # Получаем текущие значения
        temp, coef = self.calibration_points[index]
        # Создаем диалоговое окно для редактирования
        self.open_edit_dialog(index, temp, coef)

    def open_edit_dialog(self, index, temp, coef):
        """Открытие диалогового окна для редактирования точки"""
        dialog = tk.Toplevel(self.root)
        dialog.title("Редактировать точку калибровки")
        dialog.geometry("300x150")
        dialog.transient(self.root)
        dialog.grab_set()
        # Центрируем окно
        dialog.geometry("+%d+%d" % (dialog.winfo_screenwidth()/2-150, dialog.winfo_screenheight()/2-75))
        # Поля ввода
        ttk.Label(dialog, text="Температура (°C):").grid(row=0, column=0, padx=10, pady=10, sticky=tk.W)
        temp_entry = ttk.Entry(dialog, width=15)
        temp_entry.grid(row=0, column=1, padx=10, pady=10)
        temp_entry.insert(0, str(temp))
        ttk.Label(dialog, text="Коэффициент:").grid(row=1, column=0, padx=10, pady=10, sticky=tk.W)
        coef_entry = ttk.Entry(dialog, width=15)
        coef_entry.grid(row=1, column=1, padx=10, pady=10)
        coef_entry.insert(0, str(coef))
        def save_changes():
            try:
                new_temp = float(temp_entry.get())
                new_coef = float(coef_entry.get())
                # Обновляем данные
                self.calibration_points[index] = (new_temp, new_coef)
                # Обновляем отображение в Treeview
                item_id = self.points_tree.get_children()[index]
                self.points_tree.item(item_id, values=(f"{new_temp:.2f}", f"{new_coef:.4f}"))
                self.result_text.insert(tk.END, f"Точка калибровки обновлена: {new_temp}°C -> {new_coef}\n")
                self.result_text.see(tk.END)
                dialog.destroy()
            except ValueError:
                messagebox.showerror("Ошибка", "Введите корректные числовые значения", parent=dialog)
        # Кнопки
        button_frame = ttk.Frame(dialog)
        button_frame.grid(row=2, column=0, columnspan=2, pady=10)
        ttk.Button(button_frame, text="Сохранить", command=save_changes).pack(side=tk.LEFT, padx=5)
        ttk.Button(button_frame, text="Отмена", command=dialog.destroy).pack(side=tk.LEFT, padx=5)

    def delete_calibration_point(self):
        """Удаление выбранной точки калибровки"""
        selection = self.points_tree.selection()
        if not selection:
            return
        if messagebox.askyesno("Подтверждение", "Вы действительно хотите удалить выбранную точку калибровки?", parent=self.root):
            # Получаем индекс выбранной строки
            item = selection[0]
            index = self.points_tree.index(item)
            # Удаляем из данных и из отображения
            del self.calibration_points[index]
            self.points_tree.delete(item)
            self.result_text.insert(tk.END, "Точка калибровки удалена\n")
            self.result_text.see(tk.END)
            # Отключаем кнопки, так как выбор сброшен
            self.edit_point_btn.config(state=tk.DISABLED)
            self.delete_point_btn.config(state=tk.DISABLED)

    def get_correction_coefficient(self, temperature):
        if len(self.calibration_points) < 2:
            return 0.0  # Без калибровки коррекция равна 0
        # Сортируем точки по температуре
        points = sorted(self.calibration_points)
        temps = [p[0] for p in points]
        coefs = [p[1] for p in points]
        # Интерполяция
        if temperature <= temps[0]:
            return coefs[0]
        elif temperature >= temps[-1]:
            return coefs[-1]
        else:
            f = interp1d(temps, coefs, kind='linear')
            return float(f(temperature))

    def plot_calibration(self):
        if len(self.calibration_points) < 2:
            messagebox.showwarning("Предупреждение", "Добавьте хотя бы 2 точки калибровки")
            return
        points = sorted(self.calibration_points)
        temps = [p[0] for p in points]
        coefs = [p[1] for p in points]
        # Создаем более плотную сетку для интерполяции
        temp_range = np.linspace(min(temps), max(temps), 100)
        f = interp1d(temps, coefs, kind='linear')
        coef_range = f(temp_range)
        # Создаем график
        fig, ax = plt.subplots(figsize=(8, 6))
        ax.plot(temps, coefs, 'ro', label='Точки калибровки')
        ax.plot(temp_range, coef_range, 'b-', label='Интерполяция')
        ax.set_xlabel('Температура (°C)')
        ax.set_ylabel('Коэффициент коррекции (°C)')
        ax.set_title('График калибровки')
        ax.legend()
        ax.grid(True)
        # Показываем график в новом окне
        plot_window = tk.Toplevel(self.root)
        plot_window.title("График калибровки")
        plot_window.geometry("800x600")
        # Центрируем окно
        plot_window.geometry("+%d+%d" % (plot_window.winfo_screenwidth()/2-400, plot_window.winfo_screenheight()/2-300))
        canvas = FigureCanvasTkAgg(fig, plot_window)
        canvas.draw()
        canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True)

    # --- Новая функция очистки истории ---
    def clear_history(self):
        self.history_text.delete(1.0, tk.END)
        self.temperature_data.clear()
        self.result_text.insert(tk.END, "История измерений очищена.\n")
        self.result_text.see(tk.END)

    def export_history(self):
        """Экспорт истории измерений в CSV файл"""
        if not self.temperature_data:
            messagebox.showwarning("Предупреждение", "Нет данных для экспорта")
            return
        filename = filedialog.asksaveasfilename(
            defaultextension=".csv",
            filetypes=[("CSV files", "*.csv"), ("All files", "*.*")],
            title="Экспорт истории измерений"
        )
        if filename:
            try:
                with open(filename, 'w', newline='', encoding='utf-8') as csvfile:
                    writer = csv.writer(csvfile)
                    # Заголовки (добавляем столбец для погрешности)
                    writer.writerow(['Время', 'Температура (без коррекции)', 'Температура (тела)', 'Тип измерения', 'Эталон (°C)', 'Погрешность (°C)'])
                    # Данные
                    for record in self.temperature_data:
                        # Подготавливаем значения для погрешности и эталона
                        ref_temp = record.get('reference', '')
                        error_val = record.get('error', '') if ref_temp != '' else ''
                        writer.writerow([
                            record['timestamp'],
                            f"{record['raw']:.2f}",
                            f"{record['corrected']:.2f}",
                            record['type'],
                            f"{ref_temp:.2f}" if ref_temp != '' else ref_temp,
                            f"{error_val:+.2f}" if error_val != '' else error_val
                        ])
                messagebox.showinfo("Успех", f"История измерений экспортирована в {filename}")
            except Exception as e:
                messagebox.showerror("Ошибка", f"Ошибка при экспорте: {str(e)}")

    def import_history(self):
        """Импорт истории измерений из CSV файла"""
        filename = filedialog.askopenfilename(
            filetypes=[("CSV files", "*.csv"), ("All files", "*.*")],
            title="Импорт истории измерений"
        )
        if filename:
            try:
                with open(filename, 'r', encoding='utf-8') as csvfile:
                    reader = csv.reader(csvfile)
                    next(reader)  # Пропускаем заголовки
                    imported_data = []
                    for row in reader:
                        if len(row) >= 4:
                            record = {
                                'timestamp': row[0],
                                'raw': float(row[1]),
                                'corrected': float(row[2]),
                                'type': row[3]
                            }
                            # Проверяем наличие данных о погрешности и эталоне (столбцы 4 и 5)
                            if len(row) >= 6 and row[4] and row[5]:
                                try:
                                    record['reference'] = float(row[4])
                                    # Убираем знак '+' если он есть, перед преобразованием
                                    error_str = row[5]
                                    if error_str.startswith('+'):
                                        error_str = error_str[1:]
                                    record['error'] = float(error_str)
                                except ValueError:
                                    pass # Игнорируем ошибки преобразования погрешности/эталона

                            imported_data.append(record)
                # Добавляем импортированные данные в историю
                self.temperature_data.extend(imported_data)
                # Обновляем отображение истории
                for record in imported_data:
                    # Формируем строку истории, как в `process_temperature_response`
                    error_message = ""
                    if 'error' in record and 'reference' in record:
                         error_message = f" | Погрешность: {record['error']:+.2f}°C"
                    history_entry = f"{record['timestamp']} | {record['raw']:.2f}°C | {record['corrected']:.2f}°C | {record['type']}{error_message}\n"
                    self.history_text.insert(tk.END, history_entry)
                self.history_text.see(tk.END)
                messagebox.showinfo("Успех", f"Импортировано {len(imported_data)} записей")
            except Exception as e:
                messagebox.showerror("Ошибка", f"Ошибка при импорте: {str(e)}")

    def export_calibration_points(self):
        """Экспорт точек калибровки в CSV файл"""
        if not self.calibration_points:
            messagebox.showwarning("Предупреждение", "Нет точек калибровки для экспорта")
            return
        filename = filedialog.asksaveasfilename(
            defaultextension=".csv",
            filetypes=[("CSV files", "*.csv"), ("All files", "*.*")],
            title="Экспорт точек калибровки"
        )
        if filename:
            try:
                with open(filename, 'w', newline='', encoding='utf-8') as csvfile:
                    writer = csv.writer(csvfile)
                    # Заголовки
                    writer.writerow(['Температура (°C)', 'Коэффициент'])
                    # Данные
                    for temp, coef in self.calibration_points:
                        writer.writerow([f"{temp:.2f}", f"{coef:.4f}"])
                messagebox.showinfo("Успех", f"Точки калибровки экспортированы в {filename}")
            except Exception as e:
                messagebox.showerror("Ошибка", f"Ошибка при экспорте: {str(e)}")

    def import_calibration_points(self):
        """Импорт точек калибровки из CSV файла"""
        filename = filedialog.askopenfilename(
            filetypes=[("CSV files", "*.csv"), ("All files", "*.*")],
            title="Импорт точек калибровки"
        )
        if filename:
            try:
                with open(filename, 'r', encoding='utf-8') as csvfile:
                    reader = csv.reader(csvfile)
                    next(reader)  # Пропускаем заголовки
                    imported_points = []
                    for row in reader:
                        if len(row) >= 2:
                            imported_points.append((float(row[0]), float(row[1])))
                # Добавляем импортированные точки
                self.calibration_points.extend(imported_points)
                # Обновляем отображение в Treeview
                for temp, coef in imported_points:
                    self.points_tree.insert('', tk.END, values=(f"{temp:.2f}", f"{coef:.4f}"))
                messagebox.showinfo("Успех", f"Импортировано {len(imported_points)} точек калибровки")
            except Exception as e:
                messagebox.showerror("Ошибка", f"Ошибка при импорте: {str(e)}")

if __name__ == "__main__":
    root = tk.Tk()
    app = TemperatureMeterApp(root)
    root.mainloop()