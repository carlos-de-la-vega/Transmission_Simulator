import os
import random
from tkinter import *
from tkinter import ttk, filedialog, messagebox
from PIL import ImageTk, Image
from io import BytesIO

root = Tk()
root.title("Hex Visualizer")
root.state("zoomed")

# Global variables
current_folder = ""  # Store the currently opened folder
image_label = None   # Store the label widget to display the image
img_tk = None        # Keep reference to the PhotoImage to avoid garbage collection

# Functions---------------------------------------------------------------------------------------------------------------------------
def browse_folder():
    global current_folder
    folder = filedialog.askdirectory()
    archives.delete(0, END)
    if folder:
        current_folder = folder
        files = os.listdir(folder)
        for file in files:
            archives.insert(END, file)
        status_bar.config(text=f"Folder loaded: {folder}")

def show_selected_image(event):
    global img_tk, image_label, current_folder
    selected_file = archives.get(ANCHOR)
    if selected_file:
        image_path = os.path.join(current_folder, selected_file)
        try:
            img = Image.open(image_path)
            frame_width = Image_Frame.winfo_width()
            frame_height = Image_Frame.winfo_height()
            img_ratio = img.width / img.height
            frame_ratio = frame_width / frame_height
            if img_ratio > frame_ratio:
                new_width = frame_width
                new_height = int(new_width / img_ratio)
            else:
                new_height = frame_height
                new_width = int(new_height * img_ratio)
            img = img.resize((new_width, new_height), Image.ANTIALIAS)
            img_tk = ImageTk.PhotoImage(img)
            if not image_label:
                image_label = Label(Image_Frame, image=img_tk)
                image_label.pack(fill=BOTH, expand=False)  # Keep fixed size
            else:
                image_label.config(image=img_tk)
            image_label.image = img_tk  # Avoid garbage collection
        except Exception as e:
            messagebox.showerror("Error", f"Unable to open image: {e}")

def start_simulation():
    try:
        rescale = rescale_entry.get() / 100       # Leer la reescalabilidad (como porcentaje)
        num_segments = int(fragment_entry.get())  # Leer el número de fragmentos
        chunk_size = int(chunk_entry.get())       # Leer el tamaño del fragmento (máximo 46)
        reps = int(reps_entry.get())              # Leer la redundancia de los fragmentos
        loss = loss_slider.get() / 100            # Leer el valor del slider (como porcentaje)
    except ValueError:
        messagebox.showerror("Error", "Please enter valid numeric values for the parameters.")
        return
    selected_file = archives.get(ANCHOR)  # Obtener el archivo seleccionado
    if not selected_file:
        messagebox.showwarning("No file selected", "Please select an image file from the list.")
        return
    image_path = os.path.join(current_folder, selected_file)  # Construir la ruta completa de la imagen
    if os.path.isfile(image_path):
        try:
            image = Image.open(image_path)
            width, height = image.size
            image_width, image_height = int(width * rescale), int(height * rescale)  # Escalar al 5%
            resized_image = image.resize((image_width, image_height))
            output_dir = os.path.join(current_folder, "segments")
            outputtxt = os.path.join(output_dir, 'all_segments_hex.txt')
            segment_image(resized_image, output_dir, image_width, image_height, chunk_size, num_segments, reps)
            fragment_lines_count = segment_image(resized_image, output_dir, image_width, image_height, chunk_size, num_segments, reps)
            output_text.insert(END, f"Image segmented\n")
            output_text.see("end")
            simulate_data_loss(output_dir, loss, outputtxt)
            output_text.insert(END, f"Data loss simulated\n")
            output_text.see("end")
            file_size = os.path.getsize(outputtxt)  # Tamaño del archivo maestro en bytes
            with open(outputtxt, 'r') as f:
                total_lines = sum(1 for _ in f)  # Número total de líneas en el archivo maestro
            filesize_label.config(text=f"Master segment file size: {file_size} bytes")
            filelines_label.config(text=f"Master segment lines: {total_lines}")
            image_width, image_height = 1156, 868  # Ajustar dimensiones según sea necesario
            final_image_path = os.path.join(current_folder, "reconstructed_image.jpg")
            final_image_path = final_image_path.replace("\\", "/")
            reconstruct_image(outputtxt, final_image_path, image_width, image_height, num_segments, chunk_size, fragment_lines_count)
            output_text.insert(END, f"Reconstruction completed\n")
            output_text.see("end")
            update_file_list()
            show_reconstructed_image(final_image_path)
            messagebox.showinfo("Success", "Image segmented and data loss simulated successfully! The image  has been reconstructed.")
        except Exception as e:
            messagebox.showerror("Error", f"Unable to process image: {e}")
    else:
        messagebox.showerror("Error", "Selected file is not a valid image.")

def extract_and_prepend_chars(hex_data, start_pos=188, end_pos=196):
    start_of_scan = hex_data.find('ffda')
    if start_of_scan != -1:
        header = hex_data[:start_of_scan + 19]
        relevant_data = hex_data[start_of_scan + 19:]
        if len(header) >= end_pos:
            chars_to_prepend = header[start_pos:end_pos]                    # Extraer los caracteres 193 a 196 (índices 192 a 196)
            new_hex_data = chars_to_prepend + relevant_data
            return new_hex_data
        else:
            output_text.insert(END, "Encabezado más corto de lo esperado. No se extrajeron caracteres.")
            output_text.see("end")
            return hex_data[start_of_scan + 19:]
    else:
        output_text.insert(END, "No se encontró 'ffda' en los datos hexadecimales.")
        output_text.see("end")
        return hex_data

def segment_image(image, output_dir, width, height, chunk_size, num_segments, reps):
    segment_width = width // num_segments
    os.makedirs(output_dir, exist_ok=True)
    all_hex_file_path = os.path.join(output_dir, "all_segments_hex.txt")  # Archivo maestro con todos los fragmentos
    fragment_lines_count = {}  # Diccionario para almacenar las líneas esperadas por fragmento
    with open(all_hex_file_path, 'w') as all_hex_file:
        all_fragments = []
        for i in range(num_segments):
            left = i * segment_width
            right = (i + 1) * segment_width if i != num_segments - 1 else width  # Último segmento toma el resto
            segment = image.crop((left, 0, right, height)).convert('L')  # Recortar y guardar cada segmento
            segment_data = BytesIO()
            segment.save(segment_data, format='JPEG')
            hex_data = segment_data.getvalue().hex()
            modified_hex_data = extract_and_prepend_chars(hex_data)
            hex_lines = [modified_hex_data[j:j + chunk_size] for j in range(0, len(modified_hex_data), chunk_size)]
            fragment_lines_count[i + 1] = len(hex_lines)
            with open(f"{output_dir}/segment_{i + 1}.txt", 'w') as f:
                for line_num, line in enumerate(hex_lines):
                    line = line.ljust(chunk_size, 'f') # Completar la línea con 'f' si es necesario
                    header = f"{i + 1:02X}{line_num + 1:02X}{line}"  # Ajuste para 3 dígitos en la línea
                    if line_num == len(hex_lines) - 1:
                        f.write(header)
                    else:
                        f.write(header + "\n")
            for line_num, line in enumerate(hex_lines):
                line = line.ljust(chunk_size, 'f')
                header = f"{i + 1:02X}{line_num + 1:02X}{line}"
                all_fragments.append(header)
            for _ in range(reps):
                for line_num, line in enumerate(hex_lines):
                    line = line.ljust(chunk_size, 'f')
                    header = f"{i + 1:02X}{line_num + 1:02X}{line}"
                    if i == num_segments - 1 and line_num == len(hex_lines) - 1 and _ == reps - 1:
                        all_hex_file.write(header)  # Evitar salto de línea en el último elemento
                    else:
                        all_hex_file.write(header + "\n")
    with open(all_hex_file_path, 'r') as file:
        lines = file.readlines()
    with open(all_hex_file_path, 'w') as all_hex_file:
        for idx, line in enumerate(lines):
            if idx == len(lines) - 1:
                all_hex_file.write(f"{idx}:{line.strip()}")
            else:
                all_hex_file.write(f"{idx}:{line}")
    return fragment_lines_count

                        
def simulate_data_loss(output_dir, loss, outxt):
    inputtxt = os.path.join(output_dir, 'all_segments_hex.txt')
    try:
        with open(inputtxt, 'r') as file:
            lines = file.readlines()  # Leer las líneas del archivo de entrada
        line_loss = int(len(lines) * loss)  # Determinar el número de líneas a eliminar
        index_del = set(random.sample(range(len(lines)), line_loss))  # Seleccionar índices aleatorios a eliminar
        with open(outxt, 'w') as file:
            for i, linea in enumerate(lines):
                if i not in index_del:
                    file.write(linea)  # Escribir las líneas restantes en el archivo de salida
        output_text.insert(END, f"{line_loss} of {len(lines)} deleted. Remaining lines saved at {outxt}.\n")
        output_text.see("end")
    except Exception as e:
        output_text.insert(END, f"Error during data loss simulation: {e}\n")
        output_text.see("end")

def clear_kernel():
    output_text.delete("1.0", END)

def parse_hex_file(hex_file, num_segments):
    segments = {i: [] for i in range(1, num_segments + 1)}  # Diccionario para almacenar los datos de cada fragmento
    seen_lines = set()  # Conjunto para almacenar las líneas únicas y detectar duplicados
    HEADER_SIZE = 4  # Tamaño de la cabecera hexadecimal
    with open(hex_file, 'r') as file:
        for line in file:
            line = line.split(":", 1)[-1].strip()
            header = line[:HEADER_SIZE]
            fragment = int(header[:2], 16)  # Primeros dos dígitos: número del fragmento en hexadecimal
            line_number = int(header[2:], 16)  # Siguientes dos dígitos: número de línea en hexadecimal
            data = line[HEADER_SIZE:].strip()  # Resto es la trama de datos
            unique_key = (fragment, line_number, data)
            if unique_key not in seen_lines:
                seen_lines.add(unique_key)
                if fragment in segments:
                    segments[fragment].append((line_number, data))  # Almacenar en el fragmento correspondiente
    for fragment in segments:
        segments[fragment].sort(key=lambda x: x[0])  # Ordena cada segmento por número de línea
    return segments

def setup_fragments_gallery():
    for widget in GalleryGlobal_Frame.winfo_children():
        widget.destroy()
    gallery_canvas = Canvas(GalleryGlobal_Frame)
    gallery_canvas.pack(side=LEFT, fill=BOTH, expand=True)
    scrollbar_x = Scrollbar(GalleryGlobal_Frame, orient=HORIZONTAL, command=gallery_canvas.xview)
    scrollbar_x.pack(side=BOTTOM, fill=X)
    scrollbar_y = Scrollbar(GalleryGlobal_Frame, orient=VERTICAL, command=gallery_canvas.yview)
    scrollbar_y.pack(side=RIGHT, fill=Y)
    gallery_canvas.config(xscrollcommand=scrollbar_x.set)
    gallery_canvas.config(yscrollcommand=scrollbar_y.set)
    gallery_frame = Frame(gallery_canvas)
    gallery_canvas.create_window((0, 0), window=gallery_frame, anchor="nw")
    gallery_frame.bind("<Configure>", lambda e: gallery_canvas.config(scrollregion=gallery_canvas.bbox("all")))
    return gallery_frame

def setup_bottom_frame_scroll():
    for widget in bottom_frame.winfo_children():
        widget.destroy()
    bottom_canvas = Canvas(bottom_frame)
    bottom_canvas.pack(side=LEFT, fill=BOTH, expand=True)
    scrollbar_y = Scrollbar(bottom_frame, orient=VERTICAL, command=bottom_canvas.yview)
    scrollbar_y.pack(side=RIGHT, fill=Y)
    bottom_canvas.config(yscrollcommand=scrollbar_y.set)
    bottom_inner_frame = Frame(bottom_canvas)
    bottom_canvas.create_window((0, 0), window=bottom_inner_frame, anchor="nw")
    bottom_inner_frame.bind("<Configure>", lambda e: bottom_canvas.config(scrollregion=bottom_canvas.bbox("all")))
    return bottom_inner_frame

def update_progress_bars(fragment_data, fragment_lines_count):
    bottom_inner_frame = setup_bottom_frame_scroll()
    for fragment_id, lineas_faltantes in fragment_data.items():
        full_lines = fragment_lines_count[fragment_id]  # Total de líneas de datos esperadas
        lines_present = full_lines - len(lineas_faltantes)  # Líneas presentes realmente
        progreso = (lines_present / full_lines) * 100
        progress_bar = ttk.Progressbar(bottom_inner_frame, length=500, value=progreso)
        fragment_label = Label(bottom_inner_frame, text=f"Fragment {fragment_id}: {int(progreso)}% complete")
        fragment_label.pack(anchor="w", padx=10, pady=5, fill=X, expand=True)
        progress_bar.pack(anchor="w", padx=10, pady=5, fill=X, expand=True)

def reconstruct_image(hex_file, output_image, image_width, image_height, num_segments, chunk_size, fragment_lines_count, header_file="header.txt"):
    segment_width = image_width // num_segments
    reconstructed_image = Image.new('L', (image_width, image_height))  # Crear imagen completa en escala de grises
    segments = parse_hex_file(hex_file, num_segments)  # Organizar los datos por fragmento y línea
    reconstructed_dir = os.path.join(current_folder, "segment_images")
    os.makedirs(reconstructed_dir, exist_ok=True)
    gallery_frame = setup_fragments_gallery()
    fragment_data = {}
    with open(header_file, 'r') as file:
        header_template = file.read().strip()
    for i in range(1, num_segments + 1):
        left = (i - 1) * segment_width
        right = i * segment_width if i != num_segments else image_width  # Manejar el último segmento
        if segments[i]:                                                
            first_data_line = segments[i][0][1]
            index, first_data_line = segments[i][0]
            updated_header = header_template.replace("ZZZZZZZZZ", first_data_line[:9])
            new_trama = first_data_line[9:]
            segments[i] = [(index, new_trama)] + segments[i][1:]
            segment_data = updated_header + ''.join([data for _, data in segments[i]])
        else:
            segment_data = header_template.replace("ZZZZZZZZZ", "000000000")
        lineas_presentes = {line_number for line_number, _ in segments[i]}
        full_lines = fragment_lines_count[i]
        lineas_faltantes = [line for line in range(1,full_lines) if line not in lineas_presentes]
        fragment_data[i] = lineas_faltantes
        if lineas_faltantes:
            for missing_line in lineas_faltantes:
                segment_data += '00' * (chunk_size // 2)
        end_index = segment_data.find('ffd9')
        if end_index != -1:
            segment_data = segment_data[:end_index + 4]
        try:
            segment_bytes = bytes.fromhex(segment_data)
            segment = Image.open(BytesIO(segment_bytes)).convert('L')
        except (ValueError, OSError):  # Si ocurre un error, se crea un segmento vacío
            segment = Image.new('1', (right - left, image_height))
            output_text.insert(END, f"Segment {i} is corrupted or missing, replaced with a color segment.\n")
            output_text.see("end")
        segment_width_actual = right - left
        if segment.size != (segment_width_actual, image_height):
            segment = segment.resize((segment_width_actual, image_height))
        fragment_path = os.path.join(reconstructed_dir, f"segment_{i}.jpg")
        segment.save(fragment_path)
        reconstructed_image.paste(segment, (left, 0, right, image_height))
        img_fragment = ImageTk.PhotoImage(segment)
        fragment_label = Label(gallery_frame, image=img_fragment)
        fragment_label.image = img_fragment  # Guardar referencia para evitar recolección de basura
        fragment_label.grid(row=0, column=i, padx=5, pady=5, sticky="ns")
    reconstructed_image.save(output_image)
    update_progress_bars(fragment_data, fragment_lines_count)

def update_file_list():
    archives.delete(0, END)
    files = os.listdir(current_folder)
    for file in files:
        archives.insert(END, file)
    status_bar.config(text=f"Folder loaded: {current_folder}")

def show_reconstructed_image(image_path):
    global img_tk, image_label
    try:
        img = Image.open(image_path)
        frame_width = Image_Frame.winfo_width()
        frame_height = Image_Frame.winfo_height()
        img_ratio = img.width / img.height
        frame_ratio = frame_width / frame_height
        if img_ratio > frame_ratio:
            new_width = frame_width
            new_height = int(new_width / img_ratio)
        else:
            new_height = frame_height
            new_width = int(new_height * img_ratio)
        img = img.resize((new_width, new_height), Image.ANTIALIAS)
        img_tk = ImageTk.PhotoImage(img)
        if not image_label:
            image_label = Label(Image_Frame, image=img_tk)
            image_label.pack(fill=BOTH, expand=False)  # Keep fixed size
        else:
            image_label.config(image=img_tk)
        image_label.image = img_tk  # Evitar que la imagen se recolecte como basura
    except Exception as e:
        messagebox.showerror("Error", f"Unable to open image: {e}")

# Menu Frame--------------------------------------------------------------------------------------------------------------------------
menubar = Menu(root)
# Files menu
filemenu = Menu(menubar, tearoff=0)
menubar.add_cascade(label="File", menu=filemenu)
filemenu.add_command(label="Open folder", command=browse_folder)
filemenu.add_separator()
filemenu.add_command(label="Exit", command=root.quit)
# configuration
root.config(menu=menubar)

# Status Frame------------------------------------------------------------------------------------------------------------------------
status_frame = LabelFrame(root)
status_frame.pack(fill=BOTH, side=BOTTOM)
status_frame.configure(bg="white")
status_bar = Label(status_frame, text="Folder loaded: ", bd=0, relief=SUNKEN, anchor=W)
status_bar.pack(side=BOTTOM, fill=X)

# Main Frame--------------------------------------------------------------------------------------------------------------------------
mainframe = ttk.PanedWindow(root, orient=HORIZONTAL)
mainframe.pack(fill=BOTH, expand=True)
dataviewer_frame = ttk.Frame(mainframe, relief=GROOVE)
image_frame = ttk.Frame(mainframe, relief=GROOVE)
param_frame = ttk.Frame(mainframe)
mainframe.add(dataviewer_frame, weight=10)
mainframe.add(image_frame, weight=50)
mainframe.add(param_frame, weight=1)

# Split image_frame into two vertical frames
top_image_frame = ttk.Frame(image_frame, relief=GROOVE)
bottom_frame = ttk.Frame(image_frame, relief=GROOVE)
top_image_frame.pack(side=TOP, fill=BOTH, expand=True)
bottom_frame.pack(side=BOTTOM, fill=BOTH, expand=True)

archives_scroll = Scrollbar(dataviewer_frame, orient=VERTICAL)
global archives
archives = Listbox(dataviewer_frame, yscrollcommand=archives_scroll.set)
archives_scroll.config(command=archives.yview)
archives_scroll.pack(side=RIGHT, fill=Y)
archives.pack(side=BOTTOM, anchor=SW, fill=BOTH, expand=True)

# Bind the double-click event to show the selected image
archives.bind("<Double-1>", show_selected_image)

# dataviewer_frame contents
viewerButton_frame = ttk.Frame(dataviewer_frame, relief=FLAT)
viewerButton_frame.pack(side=TOP, fill=X)
OpenDir_button = Button(viewerButton_frame, text="Open folder", padx=5, activebackground="grey", command=browse_folder)
OpenDir_button.pack(side=LEFT, anchor=N, padx=10, pady=10)

# image_frame contents
imageTabs = ttk.Notebook(top_image_frame)
imageTabs.pack(side=LEFT, anchor=S, fill=BOTH, expand=True, padx=1, pady=1)
Tag01 = Frame(imageTabs)
Tag01.pack(side=LEFT, anchor=S, fill=BOTH, expand=True)
Tag02 = Frame(imageTabs)
Tag02.pack(side=LEFT, anchor=S, fill=BOTH, expand=True)
imageTabs.add(Tag01, text="Full image")
imageTabs.add(Tag02, text="Fragments")

# Image tag (for full image display)
Image_Frame = Frame(Tag01)
Image_Frame.pack(fill=BOTH, expand=True)  # Ensure it expands to occupy all space
Image_Frame.pack_propagate(False)  # Prevents auto-expansion based on content

# Fragments tag
GalleryGlobal_Frame = Frame(Tag02, padx=10, pady=10)
GalleryGlobal_Frame.pack(fill=BOTH, expand=True)

# Fragments (bottom_frame)
bottom_label = Label(bottom_frame, text="...", font=("Segoe", 15))
bottom_label.pack(padx=10, pady=10)

# param_frame contents
rescale_label = Label(param_frame, text="Image scaling (%):", padx=10, pady=10)
rescale_label.pack(anchor="nw")
rescale_entry = Scale(param_frame, from_=0, to=100, orient="horizontal")
rescale_entry.pack(anchor="nw", fill="x")
rescale_entry.set(5)

fragment_label = Label(param_frame, text="Nº of fragments:", padx=10, pady=10)
fragment_label.pack(anchor="nw")
fragment_entry = Entry(param_frame)
fragment_entry.pack(anchor="nw", fill="x")
fragment_entry.insert(0,'20')

chunk_label = Label(param_frame, text="Chunk size (characters per hex-line):", padx=10, pady=10)
chunk_label.pack(anchor="nw")
chunk_entry = Entry(param_frame)
chunk_entry.pack(anchor="nw", fill="x")
chunk_entry.insert(0,'42')

reps_label = Label(param_frame, text="Fragment redundance:", padx=10, pady=10)
reps_label.pack(anchor="nw")
reps_entry = Entry(param_frame)
reps_entry.pack(anchor="nw", fill="x")
reps_entry.insert(0,'1')

loss_label = Label(param_frame, text="Data loss simulation:", padx=10, pady=10)
loss_label.pack(anchor="nw")
loss_slider = Scale(param_frame, from_=0, to=100, orient="horizontal")
loss_slider.pack(anchor="nw", fill="x")

Sim_button = Button(param_frame, text="Start simulation", padx=5, activebackground="grey")
Sim_button.pack(anchor="nw", fill="x", padx=10, pady=20)
Sim_button.config(command=start_simulation)

output_text = Text(param_frame, wrap="word")
output_text.pack(anchor="nw", fill="both", padx=10, pady=10)

clc_button = Button(param_frame, text="Clear kernel", padx=5, activebackground="grey")
clc_button.pack(anchor="ne", padx=10, pady=10)
clc_button.config(command=clear_kernel)

filesize_label = Label(param_frame, text="Master segment file size:", padx=10, pady=10)
filesize_label.pack(anchor="nw")
filelines_label = Label(param_frame, text="Master segment lines:", padx=10, pady=10)
filelines_label.pack(anchor="nw")

#Main Loop---------------------------------------------------------------------------------------------------------------------------
root.mainloop()