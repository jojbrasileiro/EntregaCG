import dash
from dash import dcc, html
from dash.dependencies import State
from dash.dependencies import Input, Output
import plotly.graph_objects as go
from collections import defaultdict
import math

class CartesianPlaneApp:
    """
    An interactive Dash app for plotting points on an integer Cartesian plane.
    - Allows users to click to add points.
    - Draws connecting lines between successive points.
    - Provides buttons to erase last point or clear all points.
    - Avoids storing repeated points.
    """

    def __init__(self, width: int = 21, height: int = 21):
        self.width = width
        self.height = height
        self.points_storage = []
        self.filled_pixels = []
        self.half_w = self.width // 2
        self.half_h = self.height // 2
        self.x_vals = list(range(-self.half_w, self.half_w + 1))
        self.y_vals = list(range(-self.half_h, self.half_h + 1))

        self.app = dash.Dash(__name__)
        self._setup_layout()
        self._register_callbacks()

    # ----------------------------------------------------------------------
    # 1. FIGURE CREATION - Using Plotly Graph Objects
    # ----------------------------------------------------------------------
    def create_figure(self, points=None, filled_pixels=None, polygon_fill_color="green", line_color="blue", line_width=2):
        fig = go.Figure()

        if filled_pixels:
            px, py = zip(*filled_pixels)
            fig.add_trace(go.Scatter(
                x=px, y=py,
                mode='markers',
                marker=dict(
                    symbol='square',
                    size=28,
                    color=polygon_fill_color,
                    opacity=0.5 
                ),
                hoverinfo='none',
                showlegend=False
        ))

        if points:
            xs, ys = zip(*points)

            # 1. Plot each point individually
            fig.add_trace(go.Scatter(
                x=xs, y=ys,
                mode='markers',
                marker=dict(size=8, color='blue'),
                showlegend=False
            ))

            # 2. Check for polygon
            polygon_detected = self._detect_polygon(points)

            if polygon_detected:
                # Draw solid closed polygon
                polygon_xs = list(xs) + [xs[0]]
                polygon_ys = list(ys) + [ys[0]]
                fig.add_trace(go.Scatter(
                    x=polygon_xs, y=polygon_ys,
                    mode='lines',
                    line=dict(color=line_color, width=line_width),
                    fill=None,
                    showlegend=False
                ))
            else:
                # Transparent connecting lines
                fig.add_trace(go.Scatter(
                    x=xs, y=ys,
                    mode='lines',
                    line=dict(color=line_color, width=line_width, dash='solid'),
                    opacity=0.3,
                    showlegend=False
                ))

        # Invisible grid for click detection
        grid_x = self.x_vals * len(self.y_vals)
        grid_y = [y for y in self.y_vals for _ in self.x_vals]
        fig.add_trace(go.Scatter(
            x=grid_x, y=grid_y,
            mode='markers',
            marker=dict(size=20, color='rgba(0,0,0,0)'),
            hoverinfo='none',
            showlegend=False
        ))

        # Axes setup
        fig.update_xaxes(
            tickmode="linear", dtick=1,
            range=[-self.half_w - 0.5, self.half_w + 0.5],
            constrain="domain",
            zeroline=True, zerolinewidth=2, zerolinecolor="black",
            showgrid=True, gridcolor="lightgray", griddash="dash"
        )
        fig.update_yaxes(
            tickmode="linear", dtick=1,
            range=[-self.half_h - 0.5, self.half_h + 0.5],
            scaleanchor="x",
            constrain="domain",
            zeroline=True, zerolinewidth=2, zerolinecolor="black",
            showgrid=True, gridcolor="lightgray", griddash="dash"
        )
        fig.update_layout(
            autosize=False,
            margin=dict(l=40, r=40, t=40, b=40),
            plot_bgcolor="white",
            clickmode="event+select"
        )
        return fig

    def _detect_polygon(self, points):
        """
        Simple polygon detection using the shoelace formula.
        Returns True if points form a simple polygon, False otherwise.
        """
        if len(points) < 3:
            return False
        xs, ys = zip(*points)
        area = 0.5 * abs(sum(xs[i] * ys[(i + 1) % len(points)] -
                             xs[(i + 1) % len(points)] * ys[i]
                             for i in range(len(points))))
        return area > 0


    # ----------------------------------------------------------------------
    # 2. ET e AET - fill polygon functions
    # ----------------------------------------------------------------------
    def _build_edge_table(self, points):
        """
        Constrói a Tabela de Arestas (ET) a partir dos vértices do polígono.

        A ET é um dicionário onde:
        - Chave: A coordenada y_min de uma aresta (a linha de varredura onde ela começa).
        - Valor: Uma lista de arestas que começam nessa linha.

        Cada aresta é representada por um dicionário contendo:
        - 'ymax': A linha de varredura onde a aresta termina.
        - 'x': A coordenada x onde a aresta começa (em y_min).
        - 'inv_slope': O inverso do coeficiente angular (1/m).
        """
        if not points:
            return {}

        # cria uma lista vazia para novas chaves automaticamente
        edge_table = defaultdict(list)
        
        # Adiciona a conexão da última aresta com a primeira para fechar o polígono
        all_points = points + [points[0]]

        for i in range(len(points)):
            p1 = all_points[i]
            p2 = all_points[i+1]

            # Ignora arestas horizontais, conforme a regra do algoritmo
            if p1[1] == p2[1]:
                continue

            # Garante que p1 seja o ponto com menor y
            if p1[1] > p2[1]:
                p1, p2 = p2, p1

            # Extrai os dados da aresta
            ymin = p1[1]
            ymax = p2[1]
            x_at_ymin = p1[0]
            
            #Calcula o inverso do coeficiente angular (1/m)
            delta_x = p2[0] - p1[0]
            delta_y = p2[1] - p1[1]
        
            edge_data = {
                'ymax': ymax,
                'x': x_at_ymin,
                'dx': delta_x,
                'dy': delta_y,
                'incremento': 0
            }

            edge_table[ymin].append(edge_data)

        return edge_table

    def _scanline_fill(self, edge_table, points):
        """
        Executa o algoritmo de preenchimento scanline usando a ET e AET.
        Retorna uma lista de pixels (x, y) a serem preenchidos.
        """
        if not edge_table:
            return []

        filled_pixels = []
        active_edge_table = []

        # Encontra o y inicial e o y final de todo o polígono
        min_y = min(edge_table.keys())
        
        # Precisamos encontrar o y_max global para saber quando parar
        max_y = max(points, key=lambda p: p[1])[1] 

        # 3. Loop principal: simulando a linha de varredura
        for y in range(min_y, max_y):
            
            # Retira os lados que terminam na linha atual (y)
            # Fazemos isso antes de adicionar novos para evitar processar uma aresta que começa e termina na mesma linha
            # Isso tambem implemnta a condição de maximos locais
            active_edge_table = [edge for edge in active_edge_table if edge['ymax'] != y]

            # Transfere novas arestas da ET para a AET
            if y in edge_table:
                active_edge_table.extend(edge_table[y])
            
            #Reordena a AET por x, caso novas arestas tenham sido adicionadas
            active_edge_table.sort(key=lambda edge: edge['x'])
            
            # Desenhe os pixels usando pares de coordenadas x da AET
            # AET deve ter um número par de arestas
            for i in range(0, len(active_edge_table), 2):
                if i + 1 < len(active_edge_table):

                    # implementação da regra de pertencimento do poligono
                    x_start = math.ceil(active_edge_table[i]['x'])
                    x_end = math.floor(active_edge_table[i+1]['x'])

                    # Efetivamente marca os pixels que serão pintados
                    for x in range(x_start, x_end):
                        filled_pixels.append((x, y))
            
            for edge in active_edge_table:
                if edge['dy'] != 0:
                    # Atualização com aritmética inteira
                    edge['incremento'] += edge['dx']
                    while abs(edge['incremento']) >= edge['dy']:
                        edge['x'] += 1 if edge['dx'] > 0 else -1
                        edge['incremento'] -= edge['dy'] if edge['dx'] > 0 else -edge['dy']
                
        return filled_pixels

    # ----------------------------------------------------------------------
    # 3. APP LAYOUT - Using Dash HTML Components
    # ----------------------------------------------------------------------
    def _setup_layout(self):
        """
        Sets up each section and component of the page layout.
        """
        self.app.layout = html.Div(
            style={
                "display": "flex",
                "flexDirection": "column",
                "alignItems": "center",
                "justifyContent": "center",
                "padding": "20px",
                "fontFamily": "Arial, sans-serif",
                "backgroundColor": "#f9f9f9",
                "minHeight": "100vh"
            },
            children=[
                # Title

                # --- Page Title ---
                html.H1(
                    "Represetação e Preenchimento Iterativo de Polígonos",
                    style={
                        "color": "#333",
                        "marginBottom": "20px",
                        "textAlign": "center",
                        "fontWeight": "700"
                    }
                ),

                # --- Plot Card ---
                html.Div(
                    style={
                        "backgroundColor": "white",
                        "padding": "20px",
                        "borderRadius": "12px",
                        "boxShadow": "0 4px 10px rgba(0,0,0,0.1)",
                        "width": "100%",
                        "maxWidth": "900px",
                        "display": "flex",
                        "justifyContent": "center",
                        "alignItems": "center"
                    },
                    children=[
                        dcc.Graph(
                            id="cartesian-plot",
                            figure=self.create_figure(),
                            style={
                                "height": "90vh",
                                "width": "90vw"
                            },
                            config={
                                "responsive": True,
                                "autosizable": True,
                            }
                        )
                    ]
                ),

                # --- Controls Card --- 
                html.Div(
                    style={
                        "marginTop": "20px",
                        "backgroundColor": "white",
                        "padding": "15px 20px",
                        "borderRadius": "12px",
                        "boxShadow": "0 4px 10px rgba(0,0,0,0.1)",
                        "width": "100%",
                        "maxWidth": "900px",
                        "display": "flex",
                        "flexDirection": "column",
                        "alignItems": "center",
                        "gap": "10px"
                    },
                    children=[
                        # --- Axis Range Controls ---
                        html.Div(
                            style={"display": "flex", "gap": "10px"},
                            children=[
                                html.Div([
                                    html.Label("X Range (half-width):"),
                                    dcc.Input(id="x-range", type="number", value=self.half_w, min=1, step=1)
                                ]),
                                html.Div([
                                    html.Label("Y Range (half-height):"),
                                    dcc.Input(id="y-range", type="number", value=self.half_h, min=1, step=1)
                                ]),
                                html.Button(
                                    "Update Axes",
                                    id="update-axes",
                                    n_clicks=0,
                                    style={
                                        "padding": "8px 16px",
                                        "borderRadius": "8px",
                                        "backgroundColor": "#17a2b8",
                                        "color": "white",
                                        "border": "none",
                                        "cursor": "pointer"
                                    }
                                )
                            ]
                        ),

                        # --- Point Controls ---
                        html.Div(
                            style={
                                "display": "flex",
                                "gap": "10px",
                                "flexWrap": "wrap",
                                "justifyContent": "center"
                            },
                            children=[
                                html.Button("Erase Last Point", id="erase-last", n_clicks=0,
                                            style={"padding": "10px 20px", "borderRadius": "8px",
                                                   "backgroundColor": "#007bff", "color": "white", "border": "none"}),
                                html.Button("Erase All Points", id="erase-all", n_clicks=0,
                                            style={"padding": "10px 20px", "borderRadius": "8px",
                                                   "backgroundColor": "#dc3545", "color": "white", "border": "none"}),
                                html.Button("Color Polygon", id="color-polygon", n_clicks=0,
                                            style={"padding": "10px 20px", "borderRadius": "8px",
                                                   "backgroundColor": "#28a745", "color": "white", "border": "none"})
                            ]
                        ),

                        html.Div(id="points-list", style={"marginTop": "10px"}),

                        html.Div(id="dummy", style={"display": "none"}), # Dummy div for clientside callback

                        # --- Line style controls ---
                        html.Div(
                            style={"display": "flex", "gap": "20px", "flexWrap": "wrap", "justifyContent": "center"},
                            children=[
                                html.Div(
                                    style={"display": "flex", "alignItems": "center", "gap": "10px"},
                                    children=[
                                        html.Label("Line Color:"),
                                        dcc.Dropdown(
                                            id="line-color",
                                            options=[
                                                {"label": "Blue", "value": "blue"},
                                                {"label": "Red", "value": "red"},
                                                {"label": "Green", "value": "green"},
                                                {"label": "Orange", "value": "orange"},
                                                {"label": "Purple", "value": "purple"},
                                                {"label": "Black", "value": "black"}
                                            ],
                                            value="blue",
                                            clearable=False,
                                            style={"width": "120px"}
                                        )
                                    ]
                                ),
                                html.Div(
                                    style={"display": "flex", "alignItems": "center", "gap": "10px"},
                                    children=[
                                        html.Label("Line Thickness:"),
                                        dcc.Input(id="line-width", type="number", value=2, min=1, step=1, style={"width": "60px"})
                                    ]
                                )
                            ]
                        ),

                        # --- Color Polygon Button --
                        html.Div(
                            style={"display": "flex", "alignItems": "center", "gap": "10px"},
                            children=[
                                html.Label("Polygon Color:"),
                                dcc.Dropdown(
                                    id="polygon-color",
                                    options=[
                                        {"label": "Blue", "value": "blue"},
                                        {"label": "Red", "value": "red"},
                                        {"label": "Green", "value": "green"},
                                        {"label": "Orange", "value": "orange"},
                                        {"label": "Purple", "value": "purple"},
                                        {"label": "Black", "value": "black"}
                                    ],
                                    value="green",  # default polygon color
                                    clearable=False,
                                    style={"width": "120px"}
                                )
                            ]
                        )
                    ]
                )
            ]
        )


    # ----------------------------------------------------------------------
    # 4. INTERACTION CALLBACKS - Using Dash Callbacks
    # ----------------------------------------------------------------------
    def _register_callbacks(self):
        """
        Getting user interaction information from dash page components and
        updating the CartesianPlane class features according to new values
        received from the page.
        """
        @self.app.callback(
            Output('cartesian-plot', 'figure'),
            Output('points-list', 'children'),
            Input('cartesian-plot', 'clickData'),
            Input('erase-last', 'n_clicks'),
            Input('erase-all', 'n_clicks'),
            Input('color-polygon', 'n_clicks'),
            Input('update-axes', 'n_clicks'),
            Input('line-color', 'value'),
            Input('line-width', 'value'),
            Input('polygon-color', 'value'),
            State('x-range', 'value'),
            State('y-range', 'value')
        )

        def update_points(clickData, erase_last, erase_all,
                        color_polygon, update_axes, 
                        line_color, line_width, polygon_color,
                        x_range, y_range):
            
            # Determine which input triggered the callback
            ctx = dash.callback_context
            trigger_id = ctx.triggered[0]['prop_id'].split('.')[0] if ctx.triggered else None

            # Button actions:
            if trigger_id == 'erase-all':
                self.points_storage.clear()

            elif trigger_id == 'erase-last' and self.points_storage:
                self.points_storage.pop()

            elif trigger_id == 'color-polygon' and self.points_storage:
                edges = self._build_edge_table(self.points_storage) 
                self._scanline_fill(edges, self.points_storage)

            elif trigger_id == 'cartesian-plot' and clickData is not None:
                x_clicked = round(clickData['points'][0]['x'])
                y_clicked = round(clickData['points'][0]['y'])
                new_point = (x_clicked, y_clicked)
                if (x_clicked in self.x_vals and y_clicked in self.y_vals 
                        and new_point not in self.points_storage):
                    self.points_storage.append(new_point)

            elif trigger_id == 'update-axes':
                self.half_w = int(x_range)
                self.half_h = int(y_range)
                self.x_vals = list(range(-self.half_w, self.half_w + 1))
                self.y_vals = list(range(-self.half_h, self.half_h + 1))
                # Drop points that fall outside new range
                self.points_storage = [(x,y) for (x,y) in self.points_storage 
                                       if x in self.x_vals and y in self.y_vals]
            
            if trigger_id in ['erase-all', 'erase-last', 'update-axes', 'cartesian-plot']:
                self.filled_pixels = []

            elif trigger_id == 'color-polygon' and self._detect_polygon(self.points_storage):
                edge_table = self._build_edge_table(self.points_storage)

                # Chama a função de preenchimento e armazena o resultado
                self.filled_pixels = self._scanline_fill(edge_table, self.points_storage)

            # Modifique a chamada de retorno
            return self.create_figure(self.points_storage,
                                    filled_pixels=self.filled_pixels, # <-- Passe os pixels
                                    polygon_fill_color=polygon_color, # <-- Passe a cor
                                    line_color=line_color,
                                    line_width=line_width
                                    ), f"Points: {self.points_storage}"
        
        self.app.clientside_callback(
          # A string abaixo é uma função JavaScript que recebe a figura como entrada
          # e não retorna nada de útil, mas cumpre o papel de resetar o clickData.
          "function(figure) { return ''; }",
          Output("dummy", "children"),
          Input("cartesian-plot", "figure")
      )

    # ----------------------------------------------------------------------
    # 4. RUN CMD - Activating Flask Server
    # ----------------------------------------------------------------------

    def run(self, debug=True):
        self.app.run(debug=debug)


if __name__ == '__main__':
    app = CartesianPlaneApp()
    app.run()