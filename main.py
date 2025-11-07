import tkinter as tk
from tkinter import ttk, messagebox, simpledialog, scrolledtext
import pandas as pd
import sqlite3
import matplotlib.pyplot as plt
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
import re


class MovieAnalysisApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Movie Analysis App")
        self.root.geometry("1100x700")  # Made window wider

        self.conn = None
        self.top_genres = []  # To store top genres for boxplot
        self.all_directors = []  # To store list of directors for dropdown

        # --- Load Data and Setup Database ---
        try:
            self.setup_database()
        except FileNotFoundError:
            messagebox.showerror("Error",
                                 "Could not find 'imdb_top_1000.csv'.\nPlease place it in the same directory as the script.")
            self.root.destroy()
            return
        except Exception as e:
            messagebox.showerror("Error", f"Failed to load data: {e}")
            self.root.destroy()
            return

        # --- Create GUI Layout ---

        # Left frame for controls
        self.control_frame = ttk.Frame(root, width=300, padding=15)
        self.control_frame.pack(side=tk.LEFT, fill=tk.Y)

        # Right frame for the plot
        self.plot_frame = ttk.Frame(root, padding=10)
        self.plot_frame.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True)

        # --- Controls ---

        # --- Search Section ---
        ttk.Label(self.control_frame, text="Search Movie:", font=('Arial', 14, 'bold')).pack(pady=(10, 5), anchor=tk.W)

        self.search_entry = ttk.Entry(self.control_frame, width=35)
        self.search_entry.pack(fill=tk.X, anchor=tk.W)

        search_button = ttk.Button(
            self.control_frame,
            text="Search",
            command=self.search_movie
        )
        search_button.pack(pady=5, anchor=tk.W)

        self.search_result_var = tk.StringVar(value="")
        self.search_result_label = ttk.Label(
            self.control_frame,
            textvariable=self.search_result_var,
            font=('Arial', 10, 'italic'),
            wraplength=270  # Wrap text
        )
        self.search_result_label.pack(pady=5, anchor=tk.W)

        ttk.Separator(self.control_frame, orient='horizontal').pack(fill=tk.X, pady=15)

        # --- NEW: Director Dropdown Section ---
        ttk.Label(self.control_frame, text="Find Movies by Director:", font=('Arial', 14, 'bold')).pack(pady=(5, 5),
                                                                                                        anchor=tk.W)

        self.director_combobox = ttk.Combobox(
            self.control_frame,
            values=self.all_directors,
            state='readonly',
            width=33
        )
        self.director_combobox.pack(fill=tk.X, anchor=tk.W)
        # Bind the selection event to a function
        self.director_combobox.bind("<<ComboboxSelected>>", self.show_movies_by_director)

        # Add a scrolled text box for director's movie list
        self.director_movie_list = scrolledtext.ScrolledText(
            self.control_frame,
            wrap=tk.WORD,
            height=8,
            font=('Arial', 9)
        )
        self.director_movie_list.pack(fill=tk.X, pady=5, anchor=tk.W)
        self.director_movie_list.insert(tk.END, "Select a director to see their movies...")
        self.director_movie_list.config(state='disabled')  # Make it read-only

        ttk.Separator(self.control_frame, orient='horizontal').pack(fill=tk.X, pady=15)
        # --- End of Director Section ---

        ttk.Label(self.control_frame, text="Select a Visualization:", font=('Arial', 14, 'bold')).pack(pady=5,
                                                                                                       anchor=tk.W)

        self.plot_choice = tk.StringVar(value="histogram")

        choices = [
            ("Rating Distribution", "histogram"),
            ("Rating vs. Votes", "scatter"),
            ("Top 10 Directors", "barchart"),
            ("Ratings by Genre", "boxplot")
        ]

        for text, value in choices:
            ttk.Radiobutton(
                self.control_frame,
                text=text,
                variable=self.plot_choice,
                value=value,
                command=self.update_plot
            ).pack(anchor=tk.W, pady=4)

        # --- Matplotlib Canvas ---
        self.fig, self.ax = plt.subplots(figsize=(8, 6))
        self.canvas = FigureCanvasTkAgg(self.fig, master=self.plot_frame)
        self.canvas.get_tk_widget().pack(fill=tk.BOTH, expand=True)

        # Show the initial plot
        self.update_plot()

        # --- Close DB on window close ---
        self.root.protocol("WM_DELETE_WINDOW", self.on_closing)

    def clean_data(self, df):
        """Cleans the DataFrame before SQL insertion."""
        if 'No_of_Votes' in df.columns:
            df['No_of_Votes'] = df['No_of_Votes'].astype(str).str.replace(r'[^\d]', '', regex=True)
            df['No_of_Votes'] = pd.to_numeric(df['No_of_Votes'], errors='coerce')
        if 'IMDB_Rating' in df.columns:
            df['IMDB_Rating'] = pd.to_numeric(df['IMDB_Rating'], errors='coerce')
        essential_cols = ['IMDB_Rating', 'No_of_Votes', 'Director', 'Genre', 'Series_Title']
        df.dropna(subset=essential_cols, inplace=True)
        return df

    def setup_database(self):
        """Loads CSV, cleans it, and loads it into an in-memory SQLite DB."""
        print("Loading and cleaning data...")
        df = pd.read_csv('imdb_top_1000.csv')
        df_cleaned = self.clean_data(df)

        print("Creating in-memory SQLite database...")
        self.conn = sqlite3.connect(':memory:')
        df_cleaned.to_sql('movies', self.conn, index=False, if_exists='replace')
        print("Data loaded into SQL table 'movies'.")

        # --- Pre-calculate Top Genres ---
        genre_df_sql = self.run_query("SELECT Genre FROM movies")
        genre_df_exploded = genre_df_sql.assign(Genre=genre_df_sql['Genre'].str.split(', ')).explode('Genre')
        genre_df_exploded['Genre'] = genre_df_exploded['Genre'].str.strip()
        self.top_genres = genre_df_exploded['Genre'].value_counts().nlargest(7).index.tolist()

        # --- NEW: Get all directors for dropdown ---
        directors_df = self.run_query("SELECT DISTINCT Director FROM movies ORDER BY Director")
        self.all_directors = directors_df['Director'].tolist()

    def run_query(self, query, params=()):
        """Helper function to run a SQL query and return a DataFrame."""
        return pd.read_sql_query(query, self.conn, params=params)

    def on_closing(self):
        """Handle window close event."""
        if self.conn:
            self.conn.close()
            print("SQL connection closed.")
        self.root.destroy()

    def search_movie(self):
        """Fetches and displays the rating for a searched movie."""
        search_term = self.search_entry.get().strip()
        if not search_term:
            self.search_result_var.set("Please enter a movie title.")
            self.search_result_label.config(foreground='orange')
            return

        query = "SELECT Series_Title, IMDB_Rating FROM movies WHERE LOWER(Series_Title) LIKE LOWER(?) LIMIT 1"
        search_param = f"%{search_term}%"

        try:
            result_df = self.run_query(query, params=(search_param,))

            if result_df.empty:
                self.search_result_var.set(f"No movie found matching '{search_term}'.")
                self.search_result_label.config(foreground='red')
            else:
                title = result_df.at[0, 'Series_Title']
                rating = result_df.at[0, 'IMDB_Rating']
                self.search_result_var.set(f"{title}\nRating: {rating}")
                self.search_result_label.config(foreground='blue')
        except Exception as e:
            self.search_result_var.set(f"An error occurred: {e}")
            self.search_result_label.config(foreground='red')

    # --- NEW: Function for Director Dropdown ---
    def show_movies_by_director(self, event=None):
        """Fetches and displays all movies for the selected director."""
        selected_director = self.director_combobox.get()
        if not selected_director:
            return

        # SQL query to get movies for the selected director
        query = """
        SELECT Series_Title, IMDB_Rating
        FROM movies
        WHERE Director = ?
        ORDER BY IMDB_Rating DESC
        """

        try:
            movies_df = self.run_query(query, params=(selected_director,))

            # Clear the text box
            self.director_movie_list.config(state='normal')  # Enable writing
            self.director_movie_list.delete('1.0', tk.END)

            if movies_df.empty:
                self.director_movie_list.insert(tk.END, "No movies found for this director.")
            else:
                # Populate the text box
                self.director_movie_list.insert(tk.END, f"Movies by {selected_director}:\n\n")
                for index, row in movies_df.iterrows():
                    self.director_movie_list.insert(tk.END, f"• {row['Series_Title']} (Rating: {row['IMDB_Rating']})\n")

            self.director_movie_list.config(state='disabled')  # Disable writing

        except Exception as e:
            self.director_movie_list.config(state='normal')
            self.director_movie_list.delete('1.0', tk.END)
            self.director_movie_list.insert(tk.END, f"An error occurred: {e}")
            self.director_movie_list.config(state='disabled')

    def update_plot(self):
        """Clears the canvas and draws the selected plot by running SQL."""
        choice = self.plot_choice.get()
        self.ax.clear()

        try:
            if choice == "histogram":
                query_hist = "SELECT IMDB_Rating FROM movies"
                ratings_df = self.run_query(query_hist)
                self.ax.hist(ratings_df['IMDB_Rating'], bins=20, edgecolor='black', alpha=0.7)
                self.ax.set_title('Distribution of Movie Ratings (from SQL)')
                self.ax.set_xlabel('IMDB_Rating (0-10)')
                self.ax.set_ylabel('Number of Movies')
                self.ax.grid(axis='y', linestyle='--', alpha=0.7)

            elif choice == "scatter":
                query_scatter = "SELECT IMDB_Rating, No_of_Votes FROM movies"
                scatter_df = self.run_query(query_scatter)
                self.ax.scatter(scatter_df['No_of_Votes'], scatter_df['IMDB_Rating'], alpha=0.5)
                self.ax.set_title('Movie Rating vs. Number of Votes (from SQL)')
                self.ax.set_xlabel('Number of Votes')
                self.ax.set_ylabel('IMDB Rating')
                self.ax.set_xscale('log')
                self.ax.grid(True, which="both", ls="--", alpha=0.5)

            elif choice == "barchart":
                query_directors = """
                SELECT Director, AVG(IMDB_Rating) AS Average_Rating
                FROM movies
                GROUP BY Director
                ORDER BY Average_Rating DESC
                LIMIT 10
                """
                directors_df = self.run_query(query_directors).set_index('Director')
                directors_df.plot(kind='bar', ax=self.ax, color='steelblue', legend=False)
                self.ax.set_title('Top 10 Directors by Average Rating (from SQL)')
                self.ax.set_xlabel('Director')
                self.ax.set_ylabel('Average IMDB Rating')
                self.ax.set_ylim(8.0, directors_df['Average_Rating'].max() + 0.2)
                plt.setp(self.ax.get_xticklabels(), rotation=45, ha='right')

            elif choice == "boxplot":
                query_genre = "SELECT Genre, IMDB_Rating FROM movies"
                genre_df = self.run_query(query_genre)

                genre_df_exploded = genre_df.assign(Genre=genre_df['Genre'].str.split(', ')).explode('Genre')
                genre_df_exploded['Genre'] = genre_df_exploded['Genre'].str.strip()

                genre_df_filtered = genre_df_exploded[genre_df_exploded['Genre'].isin(self.top_genres)]

                data_to_plot = [genre_df_filtered[genre_df_filtered['Genre'] == genre]['IMDB_Rating'] for genre in
                                self.top_genres]

                self.ax.boxplot(data_to_plot, labels=self.top_genres, vert=True, patch_artist=True)
                self.ax.set_title('Rating Distribution by Genre (from SQL)')
                self.ax.set_ylabel('IMDB Rating')
                self.ax.set_xlabel('Genre')
                plt.setp(self.ax.get_xticklabels(), rotation=30, ha='right')

        except Exception as e:
            self.ax.text(0.5, 0.5, f"Error plotting:\n{e}", ha='center', va='center', color='red')

        self.fig.tight_layout()
        self.canvas.draw()


# --- Run the Application ---
if __name__ == "__main__":
    root = tk.Tk()
    app = MovieAnalysisApp(root)
    root.mainloop()