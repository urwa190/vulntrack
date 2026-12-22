FROM nginx:1.27-alpine

RUN rm /etc/nginx/conf.d/default.conf
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY index.html style.css app.js favicon.svg /usr/share/nginx/html/

EXPOSE 80
